"""Complaint intake pipeline: validate image -> classify image + text -> fuse ->
locate -> route -> prioritise -> duplicates -> persist -> notify."""
from __future__ import annotations

import hashlib
import io
import secrets
import uuid
from datetime import datetime, timezone

import imagehash
from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..gis.geo import nearby_facilities, validate_coords
from ..ml.fusion import decide
from ..ml.image import classify_image
from ..ml.nlp import classify_text
from ..models import (AIPrediction, Department, Complaint, ComplaintAssignment, ComplaintImage, ComplaintStatusHistory,
                      DepartmentOfficer, Notification, RoutingDecision, User)
from ..routing.engine import route
from . import duplicates, priority

ALLOWED = {"image/jpeg", "image/png", "image/webp"}
Image.MAX_IMAGE_PIXELS = 40_000_000

TRANSITIONS = {
    "officer": {"assigned": {"acknowledged"}, "acknowledged": {"in_progress"}, "in_progress": {"resolved"},
                "reopened": {"acknowledged", "in_progress"}},
    "citizen": {"resolved": {"closed", "reopened"}},
}
STATUSES = ["submitted", "under_review", "assigned", "acknowledged", "in_progress", "resolved", "closed",
            "reopened", "rejected"]


async def read_image(upload: UploadFile) -> tuple[Image.Image, bytes]:
    if upload.content_type not in ALLOWED:
        raise HTTPException(415, "Only JPEG, PNG or WEBP images are accepted")
    data = await upload.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Image exceeds {settings.max_upload_mb} MB")
    try:
        Image.open(io.BytesIO(data)).verify()
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(400, "File is not a valid image")
    return img, data


def store_image(db: Session, complaint: Complaint, img: Image.Image, kind: str = "report") -> ComplaintImage:
    """Re-encode to JPEG (drops EXIF incl. embedded GPS / device data) under a random name."""
    from PIL import ImageOps
    clean = ImageOps.exif_transpose(img).convert("RGB")
    clean.thumbnail((1600, 1600))
    buf = io.BytesIO(); clean.save(buf, "JPEG", quality=88)
    raw = buf.getvalue()
    name = f"{uuid.uuid4().hex}.jpg"
    (settings.upload_dir / name).write_bytes(raw)
    ci = ComplaintImage(complaint_id=complaint.id, file_path=name, sha256=hashlib.sha256(raw).hexdigest(),
                        phash=str(imagehash.phash(clean)), width=clean.width, height=clean.height, kind=kind)
    db.add(ci)
    return ci


def analyse(img: Image.Image, description: str | None) -> dict:
    ir = classify_image(img)
    tr = classify_text(description)
    return {"image": ir, "text": tr, "final": decide(ir, tr)}


def notify(db: Session, user_id: int, complaint: Complaint, msg: str) -> None:
    db.add(Notification(user_id=user_id, complaint_id=complaint.id, message=msg))


def notify_department(db: Session, complaint: Complaint, msg: str) -> None:
    for o in db.scalars(select(DepartmentOfficer).where(DepartmentOfficer.department_id == complaint.department_id)):
        notify(db, o.user_id, complaint, msg)


def set_status(db: Session, c: Complaint, to: str, actor: User | None, remark: str | None = None) -> None:
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=to,
                                  actor_user_id=actor.id if actor else None, remark=remark))
    c.status = to
    c.updated_at = datetime.now(timezone.utc)


def assign(db: Session, c: Complaint, department_id: int, by: str, user: User | None, note: str | None) -> None:
    for a in db.scalars(select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id,
                                                          ComplaintAssignment.is_current.is_(True))):
        a.is_current = False
    db.add(ComplaintAssignment(complaint_id=c.id, department_id=department_id, assigned_by=by,
                               assigned_by_user_id=user.id if user else None, note=note))
    c.department_id = department_id
    c.department = db.get(Department, department_id)
    c.needs_review = False
    c.review_reason = None


def create_complaint(db: Session, citizen: User, img: Image.Image, description: str | None, title: str | None,
                     lat: float, lon: float, address: str | None, declared_city: str | None) -> tuple[Complaint, dict]:
    try:
        validate_coords(lat, lon)
    except ValueError as e:
        raise HTTPException(422, str(e))
    result = analyse(img, description)
    final = result["final"]
    if final["decision"] == "reject":
        return None, result  # nothing persisted for unrelated photos

    rr = route(db, final["category"], final["decision"], lat, lon, declared_city, ai_reason=final["reason"])
    loc = rr.evidence["location"]
    c = Complaint(tracking_id=f"CG-{datetime.now():%y%m}-{secrets.token_hex(3).upper()}", citizen_id=citizen.id,
                  title=title, description=description, category=final["category"], latitude=lat, longitude=lon,
                  address=address, city=loc["city"], declared_city=declared_city, district=loc["district"],
                  ward=loc["ward"] or loc["corporation"], status="submitted")
    db.add(c); db.flush()
    ci = store_image(db, c, img)
    for src in ("image", "text"):
        r = result[src]
        db.add(AIPrediction(complaint_id=c.id, source=src, category=r.get("category"), confidence=r.get("confidence"),
                            probabilities=r.get("probabilities", {}), model_version=r.get("model_version"),
                            status=r.get("status", "ok"), explanation=r.get("explanation")))
    db.add(AIPrediction(complaint_id=c.id, source="fused", category=final["category"], confidence=final["confidence"],
                        status=final["decision"], explanation=final["reason"]))
    db.add(RoutingDecision(complaint_id=c.id, outcome=rr.outcome, department_id=rr.department.id if rr.department else None,
                           reason=rr.reason, evidence=rr.evidence))
    set_status(db, c, "submitted", citizen, "Complaint submitted")

    dups = duplicates.find(db, c.category, lat, lon, ci.phash, description, exclude_id=c.id)
    if dups and dups[0]["score"] >= 0.55:
        c.duplicate_of_id = dups[0]["id"]
        orig = db.get(Complaint, dups[0]["id"]); orig.duplicate_count += 1
    facilities = nearby_facilities(db, lat, lon)
    pr = priority.assess(c.category, description, facilities, len(dups))
    c.priority, c.priority_score, c.priority_reasons = pr["level"], pr["score"], pr["reasons"]

    if rr.outcome == "assigned":
        assign(db, c, rr.department.id, "system", None, rr.reason)
        set_status(db, c, "assigned", None, f"Auto-assigned internally: {rr.reason}")
        notify(db, citizen.id, c, f"{c.tracking_id} assigned to {rr.department.name}.")
        notify_department(db, c, f"New {c.priority} priority complaint {c.tracking_id}.")
    else:
        c.needs_review, c.review_reason = True, rr.reason
        set_status(db, c, "under_review", None, rr.reason)
        notify(db, citizen.id, c, f"{c.tracking_id} received and is under review: {rr.reason}")
    db.flush()
    return c, {**result, "routing": {"outcome": rr.outcome, "reason": rr.reason,
                                     "department": rr.department.name if rr.department else None},
               "priority": pr, "duplicates": dups, "facilities": facilities}
