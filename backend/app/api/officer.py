from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..authentication.security import audit, require
from ..database import get_db
from ..models import Complaint, ResolutionEvidence, User
from ..schemas import StatusUpdateIn
from ..services import complaints as svc
from .common import brief, detail, get_visible

router = APIRouter(prefix="/api/officer", tags=["officer"])


def _dept(user: User) -> int:
    if not user.officer:
        raise HTTPException(403, "Officer is not linked to a department")
    return user.officer.department_id


@router.get("/complaints")
def list_complaints(status: str | None = None, priority: str | None = None,
                    user: User = Depends(require("officer")), db: Session = Depends(get_db)):
    q = select(Complaint).where(Complaint.department_id == _dept(user))
    if status: q = q.where(Complaint.status == status)
    if priority: q = q.where(Complaint.priority == priority)
    return [brief(c) for c in db.scalars(q.order_by(Complaint.priority_score.desc(), Complaint.created_at.desc()))]


@router.get("/stats")
def stats(user: User = Depends(require("officer")), db: Session = Depends(get_db)):
    d = _dept(user)
    by_status = dict(db.execute(select(Complaint.status, func.count()).where(Complaint.department_id == d)
                                .group_by(Complaint.status)).all())
    by_priority = dict(db.execute(select(Complaint.priority, func.count()).where(Complaint.department_id == d)
                                  .group_by(Complaint.priority)).all())
    by_cat = dict(db.execute(select(Complaint.category, func.count()).where(Complaint.department_id == d)
                             .group_by(Complaint.category)).all())
    total = sum(by_status.values())
    done = by_status.get("resolved", 0) + by_status.get("closed", 0)
    return {"department": user.officer.department.name, "total": total, "by_status": by_status,
            "by_priority": by_priority, "by_category": by_cat,
            "new": by_status.get("assigned", 0) + by_status.get("reopened", 0),
            "in_progress": by_status.get("in_progress", 0) + by_status.get("acknowledged", 0),
            "resolved": done, "resolution_rate": round(done / total, 3) if total else 0}


@router.post("/complaints/{cid}/status")
def update_status(cid: int, body: StatusUpdateIn, request: Request, user: User = Depends(require("officer")),
                  db: Session = Depends(get_db)):
    c = get_visible(db, user, cid)
    allowed = svc.TRANSITIONS["officer"].get(c.status, set())
    if body.status not in allowed or body.status == "resolved":
        raise HTTPException(409, f"Cannot move from {c.status} to {body.status} here"
                                 + (" (use /resolve with evidence)" if body.status == "resolved" else ""))
    old = c.status
    svc.set_status(db, c, body.status, user, body.remark)
    svc.notify(db, c.citizen_id, c, f"{c.tracking_id} is now {body.status.replace('_', ' ')}.")
    audit(db, user, "status_update", "complaint", c.id, {"from": old, "to": body.status}, request)
    db.commit()
    return detail(db, c, user)


@router.post("/complaints/{cid}/resolve")
async def resolve(cid: int, request: Request, remarks: str = Form(..., min_length=5, max_length=2000),
                  image: UploadFile | None = File(None), user: User = Depends(require("officer")),
                  db: Session = Depends(get_db)):
    c = get_visible(db, user, cid)
    if "resolved" not in svc.TRANSITIONS["officer"].get(c.status, set()):
        raise HTTPException(409, f"Complaint must be in progress to resolve (now {c.status})")
    img_id = None
    if image is not None and image.filename:
        img, _ = await svc.read_image(image)
        ci = svc.store_image(db, c, img, kind="resolution"); db.flush(); img_id = ci.id
    db.add(ResolutionEvidence(complaint_id=c.id, image_id=img_id, remarks=remarks, officer_user_id=user.id))
    svc.set_status(db, c, "resolved", user, remarks)
    svc.notify(db, c.citizen_id, c, f"{c.tracking_id} has been resolved. Please review and give feedback.")
    audit(db, user, "resolve", "complaint", c.id, {"image": bool(img_id)}, request)
    db.commit()
    return detail(db, c, user)
