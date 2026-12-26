from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ]{7,15}$")
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not (any(c.isdigit() for c in v) and any(c.isalpha() for c in v)):
            raise ValueError("Password must contain letters and digits")
        return v


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    phone: str | None
    role: str
    department: dict | None = None
    is_active: bool


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    authority: str
    city: str | None
    verified: bool
    source_url: str | None


class StatusUpdateIn(BaseModel):
    status: str
    remark: str | None = Field(default=None, max_length=2000)


class ReassignIn(BaseModel):
    department_id: int
    category: str | None = None
    note: str | None = Field(default=None, max_length=2000)


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class ComplaintBrief(BaseModel):
    id: int
    tracking_id: str
    title: str | None
    category: str | None
    status: str
    priority: str
    city: str | None
    latitude: float
    longitude: float
    department: str | None
    needs_review: bool
    created_at: datetime
