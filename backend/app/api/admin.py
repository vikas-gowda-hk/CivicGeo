from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from shapely.geometry import shape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..authentication.security import audit, hash_password, require
from ..config import settings
from ..database import get_db
from ..ml.categories import KEYS
from ..models import (AIPrediction, AuditLog, Complaint, Department, DepartmentOfficer, Jurisdiction, ModelVersion,
                      RoadSegment, Role, RoutingRule, TrainingCorrection, User)
from ..schemas import ReassignIn, StatusUpdateIn
from ..services import complaints as svc
from .auth import user_out
from .common import brief, detail, iso

router = APIRouter(prefix="/api/admin", tags=["admin"])
Admin = Depends(require("admin"))


@router.get("/complaints")
def all_complaints(status: str | None = None, city: str | None = None, category: str | None = None,
                   review: bool | None = None, department_id: int | None = None, limit: int = 500,
                   user: User = Admin, db: Session = Depends(get_db)):
    q = select(Complaint)
    if status: q = q.where(Complaint.status == status)
    if city: q = q.where(Complaint.city == city)
    if category: q = q.where(Complaint.category == category)
    if review is not None: q = q.where(Complaint.needs_review.is_(review))
    if department_id: q = q.where(Complaint.department_id == department_id)
    return [brief(c) for c in db.scalars(q.order_by(Complaint.created_at.desc()).limit(min(limit, 2000)))]


@router.get("/complaints/{cid}")
def one(cid: int, user: User = Admin, db: Session = Depends(get_db)):
    c = db.get(Complaint, cid)
    if not c: raise HTTPException(404, "Not found")
    return detail(db, c, user)


@router.post("/complaints/{cid}/reassign")
def reassign(cid: int, body: ReassignIn, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    c = db.get(Complaint, cid)
    dep = db.get(Department, body.department_id)
    if not c or not dep: raise HTTPException(404, "Complaint or department not found")
    if body.category:
        if body.category not in KEYS: raise HTTPException(422, "Unknown category")
        if body.category != c.category:
            db.add(TrainingCorrection(complaint_id=c.id, predicted_category=c.category,
                                      corrected_category=body.category, admin_user_id=user.id))
            db.add(AIPrediction(complaint_id=c.id, source="admin", category=body.category, confidence=1.0,
                                status="ok", explanation=f"Corrected by admin from {c.category}"))
            c.category = body.category
    old = c.department_id
    svc.assign(db, c, dep.id, "admin", user, body.note)
    if c.status in ("submitted", "under_review", "assigned", "reopened"):
        svc.set_status(db, c, "assigned", user, f"Assigned by admin to {dep.name}" + (f": {body.note}" if body.note else ""))
    svc.notify(db, c.citizen_id, c, f"{c.tracking_id} assigned to {dep.name}.")
    svc.notify_department(db, c, f"Complaint {c.tracking_id} assigned to your department by admin.")
    audit(db, user, "reassign", "complaint", c.id, {"from_department": old, "to_department": dep.id,
                                                     "category": c.category}, request)
    db.commit()
    return detail(db, c, user)


@router.post("/complaints/{cid}/status")
def admin_status(cid: int, body: StatusUpdateIn, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    c = db.get(Complaint, cid)
    if not c: raise HTTPException(404, "Not found")
    if body.status not in svc.STATUSES: raise HTTPException(422, "Unknown status")
    old = c.status
    svc.set_status(db, c, body.status, user, body.remark)
    if body.status == "rejected": c.needs_review = False
    svc.notify(db, c.citizen_id, c, f"{c.tracking_id} is now {body.status.replace('_', ' ')}.")
    audit(db, user, "admin_status", "complaint", c.id, {"from": old, "to": body.status}, request)
    db.commit()
    return detail(db, c, user)


@router.get("/stats")
def stats(user: User = Admin, db: Session = Depends(get_db)):
    g = lambda col: dict(db.execute(select(col, func.count()).group_by(col)).all())
    dept_perf = []
    for d in db.scalars(select(Department)):
        rows = dict(db.execute(select(Complaint.status, func.count()).where(Complaint.department_id == d.id)
                               .group_by(Complaint.status)).all())
        t = sum(rows.values())
        if t:
            done = rows.get("resolved", 0) + rows.get("closed", 0)
            dept_perf.append({"department": d.name, "total": t, "resolved": done, "rate": round(done / t, 3)})
    preds = db.execute(select(AIPrediction.source, AIPrediction.status, func.count())
                       .group_by(AIPrediction.source, AIPrediction.status)).all()
    corrections = db.scalar(select(func.count()).select_from(TrainingCorrection))
    fused = db.scalar(select(func.count()).select_from(AIPrediction).where(AIPrediction.source == "fused"))
    return {"total": db.scalar(select(func.count()).select_from(Complaint)), "by_status": g(Complaint.status),
            "by_priority": g(Complaint.priority), "by_category": g(Complaint.category), "by_city": g(Complaint.city),
            "review_queue": db.scalar(select(func.count()).select_from(Complaint).where(Complaint.needs_review.is_(True))),
            "department_performance": dept_perf,
            "ai": {"predictions": [{"source": s, "status": st, "count": n} for s, st, n in preds],
                   "admin_corrections": corrections,
                   "live_correction_rate": round(corrections / fused, 3) if fused else None}}


@router.get("/export.csv")
def export(user: User = Admin, db: Session = Depends(get_db)):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["tracking_id", "category", "status", "priority", "city", "department", "latitude", "longitude", "created_at"])
    for c in db.scalars(select(Complaint).order_by(Complaint.id)):
        w.writerow([c.tracking_id, c.category, c.status, c.priority, c.city,
                    c.department.name if c.department else "", c.latitude, c.longitude, iso(c.created_at)])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=civicgeo_complaints.csv"})


# ---- users & departments ----
@router.get("/users")
def users(role: str | None = None, user: User = Admin, db: Session = Depends(get_db)):
    q = select(User)
    if role: q = q.join(Role).where(Role.name == role)
    return [user_out(u) for u in db.scalars(q.order_by(User.id))]


class UserPatch(BaseModel):
    is_active: bool


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u: raise HTTPException(404, "Not found")
    if u.id == user.id: raise HTTPException(409, "Cannot deactivate yourself")
    u.is_active = body.is_active
    audit(db, user, "user_active", "user", u.id, {"is_active": body.is_active}, request); db.commit()
    return user_out(u)


class OfficerIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    department_id: int
    designation: str | None = None


@router.post("/officers", status_code=201)
def create_officer(body: OfficerIn, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email.lower())): raise HTTPException(409, "Email exists")
    if not db.get(Department, body.department_id): raise HTTPException(404, "Department not found")
    role = db.scalar(select(Role).where(Role.name == "officer"))
    u = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role_id=role.id)
    db.add(u); db.flush()
    db.add(DepartmentOfficer(user_id=u.id, department_id=body.department_id, designation=body.designation))
    audit(db, user, "officer_create", "user", u.id, {"department_id": body.department_id}, request)
    db.commit(); db.refresh(u)
    return user_out(u)


@router.get("/departments")
def departments(user: User = Depends(require("admin", "officer")), db: Session = Depends(get_db)):
    return [{"id": d.id, "code": d.code, "name": d.name, "authority": d.authority, "city": d.city,
             "verified": d.verified, "source_url": d.source_url, "is_active": d.is_active}
            for d in db.scalars(select(Department).order_by(Department.city, Department.name))]


class DepartmentIn(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9\-]{2,40}$")
    name: str
    authority: str
    city: str | None = None
    source_url: str | None = None
    verified: bool = False


@router.post("/departments", status_code=201)
def create_department(body: DepartmentIn, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    if db.scalar(select(Department).where(Department.code == body.code)): raise HTTPException(409, "Code exists")
    d = Department(**body.model_dump()); db.add(d); db.flush()
    audit(db, user, "department_create", "department", d.id, body.model_dump(), request); db.commit()
    return {"id": d.id, "code": d.code}


@router.get("/rules")
def rules(user: User = Admin, db: Session = Depends(get_db)):
    return [{"id": r.id, "city": r.city, "category": r.category, "jurisdiction_id": r.jurisdiction_id,
             "department": r.department.name if r.department else None, "department_id": r.department_id,
             "requires_level": r.requires_level, "requires_road_owner": r.requires_road_owner,
             "verified": r.verified, "note": r.note} for r in db.scalars(select(RoutingRule).order_by(RoutingRule.city))]


class RulePatch(BaseModel):
    department_id: int | None = None
    verified: bool | None = None
    note: str | None = None


@router.patch("/rules/{rid}")
def patch_rule(rid: int, body: RulePatch, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    r = db.get(RoutingRule, rid)
    if not r: raise HTTPException(404, "Not found")
    for k, v in body.model_dump(exclude_unset=True).items(): setattr(r, k, v)
    audit(db, user, "rule_update", "routing_rule", r.id, body.model_dump(exclude_unset=True), request); db.commit()
    return {"ok": True}


# ---- GIS data loading ----
class GeoJSONIn(BaseModel):
    city: str
    level: str = Field(pattern=r"^(corporation|ward|city_core|city_extent|service_area)$")
    source: str = Field(min_length=5)
    verified: bool = True
    name_property: str = "name"
    feature_collection: dict


@router.post("/jurisdictions/geojson")
def load_jurisdictions(body: GeoJSONIn, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    cfg = json.loads(settings.jurisdiction_file.read_text(encoding="utf-8"))
    created = []
    for f in body.feature_collection.get("features", []):
        geom = f.get("geometry")
        if not geom or not shape(geom).is_valid: raise HTTPException(422, "Invalid geometry in feature")
        name = str(f.get("properties", {}).get(body.name_property, "")).strip()
        if not name: raise HTTPException(422, f"Feature missing '{body.name_property}' property")
        j = Jurisdiction(name=name, level=body.level, city=body.city, boundary_geojson=json.dumps(geom),
                         boundary_source=body.source, boundary_verified=body.verified)
        db.add(j); db.flush(); created.append(j.id)
        code = cfg.get("corporation_codes", {}).get(name.replace(" City Corporation", ""))
        if body.level == "corporation" and code:
            dep = db.scalar(select(Department).where(Department.code == code))
            for cat in cfg["corporation_categories"]:
                db.add(RoutingRule(city=body.city, category=cat, jurisdiction_id=j.id, department_id=dep.id,
                                   verified=body.verified, note=f"Auto-created from {body.source}"))
    audit(db, user, "jurisdictions_load", "jurisdiction", None, {"count": len(created), "source": body.source}, request)
    db.commit()
    return {"created": created}


class RoadsIn(BaseModel):
    city: str
    source: str = Field(min_length=5)
    feature_collection: dict  # LineStrings with properties: name, owner_type, department_code


@router.post("/roads/geojson")
def load_roads(body: RoadsIn, request: Request, user: User = Admin, db: Session = Depends(get_db)):
    n = 0
    for f in body.feature_collection.get("features", []):
        p = f.get("properties", {})
        dep = db.scalar(select(Department).where(Department.code == p.get("department_code"))) if p.get("department_code") else None
        db.add(RoadSegment(name=p.get("name", "Unnamed road"), city=body.city, owner_type=p.get("owner_type", "other"),
                           owner_department_id=dep.id if dep else None, geometry_geojson=json.dumps(f["geometry"]),
                           source=body.source)); n += 1
    audit(db, user, "roads_load", "road_segment", None, {"count": n, "source": body.source}, request); db.commit()
    return {"created": n}


@router.get("/audit")
def audit_logs(limit: int = 200, user: User = Admin, db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 1000)))
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "details": a.details, "ip": a.ip, "at": iso(a.created_at)} for a in rows]


@router.get("/corrections")
def corrections(user: User = Admin, db: Session = Depends(get_db)):
    return [{"id": t.id, "complaint_id": t.complaint_id, "predicted": t.predicted_category,
             "corrected": t.corrected_category, "verified": t.verified, "at": iso(t.created_at)}
            for t in db.scalars(select(TrainingCorrection).order_by(TrainingCorrection.id.desc()))]


@router.post("/corrections/{tid}/verify")
def verify_correction(tid: int, user: User = Admin, db: Session = Depends(get_db)):
    t = db.get(TrainingCorrection, tid)
    if not t: raise HTTPException(404, "Not found")
    t.verified = True; db.commit()
    return {"ok": True}


@router.get("/models")
def models(user: User = Admin, db: Session = Depends(get_db)):
    return [{"id": m.id, "kind": m.kind, "name": m.name, "version": m.version, "metrics": m.metrics,
             "is_active": m.is_active, "artifact_path": m.artifact_path}
            for m in db.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc()))]
