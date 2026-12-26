
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..authentication.security import audit, create_token, current_user, hash_password, verify_password
from ..database import get_db
from ..limiter import limiter
from ..models import Notification, Role, User
from ..schemas import RegisterIn, TokenOut
from .common import iso

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "phone": u.phone, "role": u.role.name,
            "is_active": u.is_active,
            "department": ({"id": u.officer.department.id, "name": u.officer.department.name,
                            "code": u.officer.department.code} if u.officer else None)}


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit("5/minute")
def register(request: Request, body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    role = db.scalar(select(Role).where(Role.name == "citizen"))
    u = User(email=body.email.lower(), full_name=body.full_name.strip(), phone=body.phone,
             password_hash=hash_password(body.password), role_id=role.id)
    db.add(u); db.flush()
    audit(db, u, "register", "user", u.id, request=request)
    db.commit(); db.refresh(u)
    return TokenOut(access_token=create_token(u), role="citizen", full_name=u.full_name)


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == form.username.lower().strip()))
    if not u or not verify_password(form.password, u.password_hash) or not u.is_active:
        raise HTTPException(401, "Incorrect email or password")
    audit(db, u, "login", "user", u.id, request=request); db.commit()
    return TokenOut(access_token=create_token(u), role=u.role.name, full_name=u.full_name)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ]{7,15}$")


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if body.full_name: u.full_name = body.full_name.strip()
    if body.phone is not None: u.phone = body.phone
    db.commit(); db.refresh(u)
    return user_out(u)


notif = APIRouter(prefix="/api/notifications", tags=["notifications"])


@notif.get("")
def my_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.created_at.desc()).limit(50))
    return [{"id": n.id, "message": n.message, "complaint_id": n.complaint_id, "is_read": n.is_read,
             "created_at": iso(n.created_at)} for n in rows]


@notif.post("/{nid}/read")
def mark_read(nid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Not found")
    n.is_read = True; db.commit()
    return {"ok": True}
