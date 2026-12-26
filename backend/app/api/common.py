from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..ml.categories import label
from ..models import Complaint, Feedback, ResolutionEvidence, User
from sqlalchemy import select


from datetime import timezone as _tz


def iso(dt):
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=_tz.utc)).isoformat()


def can_view(user: User, c: Complaint) -> bool:
    r = user.role.name
    if r == "admin":
        return True
    if r == "citizen":
        return c.citizen_id == user.id
    if r == "officer":
        return bool(user.officer) and c.department_id == user.officer.department_id
    return False


def get_visible(db: Session, user: User, cid: int) -> Complaint:
    c = db.get(Complaint, cid)
    if not c or not can_view(user, c):
        raise HTTPException(404, "Complaint not found")  # 404 (not 403) avoids leaking existence
    return c


def brief(c: Complaint) -> dict:
    return {"id": c.id, "tracking_id": c.tracking_id, "title": c.title, "category": c.category,
            "category_label": label(c.category) if c.category else None, "status": c.status, "priority": c.priority,
            "priority_score": c.priority_score, "city": c.city, "latitude": c.latitude, "longitude": c.longitude,
            "department": c.department.name if c.department else None, "department_id": c.department_id,
            "needs_review": c.needs_review, "duplicate_count": c.duplicate_count,
            "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}


def detail(db: Session, c: Complaint, user: User) -> dict:
    d = brief(c)
    show_citizen = user.role.name != "citizen" or c.citizen_id == user.id
    fb = db.scalar(select(Feedback).where(Feedback.complaint_id == c.id))
    d.update({
        "description": c.description, "address": c.address, "ward": c.ward, "district": c.district,
        "declared_city": c.declared_city, "review_reason": c.review_reason, "priority_reasons": c.priority_reasons,
        "duplicate_of_id": c.duplicate_of_id,
        "citizen": {"name": c.citizen.full_name} if show_citizen else None,
        "images": [{"id": i.id, "kind": i.kind, "url": f"/api/images/{i.id}"} for i in c.images],
        "predictions": [{"source": p.source, "category": p.category, "confidence": p.confidence, "status": p.status,
                         "model_version": p.model_version, "explanation": p.explanation,
                         "top": sorted(p.probabilities.items(), key=lambda kv: -kv[1])[:3] if p.probabilities else []}
                        for p in c.predictions],
        "routing": [{"outcome": r.outcome, "reason": r.reason, "created_at": iso(r.created_at)} for r in c.routing],
        "history": [{"from": h.from_status, "to": h.to_status, "remark": h.remark, "at": iso(h.created_at)}
                    for h in c.history],
        "resolution": [{"remarks": e.remarks, "image_id": e.image_id, "at": iso(e.created_at)}
                       for e in db.scalars(select(ResolutionEvidence).where(ResolutionEvidence.complaint_id == c.id))],
        "feedback": {"rating": fb.rating, "comment": fb.comment} if fb else None,
        "official_submission": False,
        "official_submission_note": "Assignment is internal to CivicGeo AI; no government system has confirmed receipt.",
    })
    return d
