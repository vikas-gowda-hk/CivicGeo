
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..authentication.security import audit, current_user, require
from ..config import settings
from ..database import get_db
from ..limiter import limiter
from ..models import Complaint, ComplaintImage, Feedback, User
from ..schemas import FeedbackIn
from ..services import complaints as svc
from ..services import duplicates
from .common import brief, detail, get_visible

router = APIRouter(prefix="/api/complaints", tags=["complaints"])


@router.post("/analyze")
@limiter.limit("20/minute")
async def analyze(request: Request, image: UploadFile = File(...), description: str | None = Form(None),
                  latitude: float | None = Form(None), longitude: float | None = Form(None),
                  user: User = Depends(require("citizen", "admin")), db: Session = Depends(get_db)):
    """Preview: AI result + duplicate suggestions, nothing stored."""
    img, _ = await svc.read_image(image)
    res = svc.analyse(img, description)
    if latitude is not None and longitude is not None and res["final"]["category"]:
        import imagehash
        res["duplicates"] = duplicates.find(db, res["final"]["category"], latitude, longitude,
                                            str(imagehash.phash(img.convert("RGB"))), description)
    return res


@router.post("", status_code=201)
@limiter.limit("10/minute")
async def submit(request: Request, image: UploadFile = File(...), description: str | None = Form(None, max_length=2000),
                 title: str | None = Form(None, max_length=200), latitude: float = Form(...), longitude: float = Form(...),
                 address: str | None = Form(None, max_length=400), city: str | None = Form(None, max_length=80),
                 user: User = Depends(require("citizen")), db: Session = Depends(get_db)):
    img, _ = await svc.read_image(image)
    c, result = svc.create_complaint(db, user, img, description, title, latitude, longitude, address, city)
    if c is None:
        raise HTTPException(422, {"message": result["final"]["reason"], "analysis": result})
    audit(db, user, "complaint_create", "complaint", c.id, {"tracking_id": c.tracking_id}, request)
    db.commit()
    return {"complaint": detail(db, c, user), "analysis": result}


@router.get("/mine")
def mine(user: User = Depends(require("citizen")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Complaint).where(Complaint.citizen_id == user.id).order_by(Complaint.created_at.desc()))
    return [brief(c) for c in rows]


@router.get("/track/{tracking_id}")
def track(tracking_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(Complaint).where(Complaint.tracking_id == tracking_id.upper()))
    if not c:
        raise HTTPException(404, "Complaint not found")
    return detail(db, get_visible(db, user, c.id), user)


@router.get("/{cid}")
def get_one(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return detail(db, get_visible(db, user, cid), user)


@router.post("/{cid}/feedback")
def feedback(cid: int, body: FeedbackIn, user: User = Depends(require("citizen")), db: Session = Depends(get_db)):
    c = get_visible(db, user, cid)
    if c.status not in ("resolved", "closed"):
        raise HTTPException(409, "Feedback is possible after resolution")
    if db.scalar(select(Feedback).where(Feedback.complaint_id == c.id)):
        raise HTTPException(409, "Feedback already submitted")
    db.add(Feedback(complaint_id=c.id, citizen_id=user.id, rating=body.rating, comment=body.comment))
    if c.status == "resolved":
        svc.set_status(db, c, "closed", user, f"Closed by citizen with rating {body.rating}/5")
    db.commit()
    return detail(db, c, user)


@router.post("/{cid}/reopen")
def reopen(cid: int, request: Request, reason: str = Form(..., min_length=5, max_length=1000),
           user: User = Depends(require("citizen")), db: Session = Depends(get_db)):
    c = get_visible(db, user, cid)
    if c.status != "resolved":
        raise HTTPException(409, "Only resolved complaints can be reopened")
    svc.set_status(db, c, "reopened", user, reason)
    if c.department_id:
        svc.notify_department(db, c, f"{c.tracking_id} was reopened by the citizen.")
    audit(db, user, "complaint_reopen", "complaint", c.id, {"reason": reason}, request)
    db.commit()
    return detail(db, c, user)


images = APIRouter(prefix="/api/images", tags=["images"])


@images.get("/{iid}")
def get_image(iid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ci = db.get(ComplaintImage, iid)
    if not ci:
        raise HTTPException(404, "Not found")
    get_visible(db, user, ci.complaint_id)
    path = (settings.upload_dir / ci.file_path).resolve()
    if settings.upload_dir.resolve() not in path.parents:
        raise HTTPException(400, "Bad path")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
