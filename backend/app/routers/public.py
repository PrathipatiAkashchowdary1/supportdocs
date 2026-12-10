"""Endpoints for visitors who are not signed in: the editable website content and the registration / contact form."""
import re
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.middleware.security import SlidingWindowLimiter
from app.models import Inquiry
from app.services import site_content
from app.services.workflow import notify_admins

router = APIRouter(prefix="/api/public", tags=["public"])

INQUIRY_LIMIT, INQUIRY_WINDOW_SECONDS = 5, 600.0  # per visitor address: 5 messages in 10 minutes
inquiry_limiter = SlidingWindowLimiter()
PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()\-.]{5,38}[0-9]$")


class InquiryIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=40)
    message: str = Field(min_length=5, max_length=2000)
    website: str = Field(default="", max_length=200)  # honeypot: real visitors never see or fill this field

    @field_validator("name", "message")
    @classmethod
    def _collapse(cls, v: str) -> str:
        return v if "\n" in v else " ".join(v.split())

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        if not PHONE_RE.match(v):
            raise ValueError("Enter a valid phone number, for example +91 98765 43210.")
        return v


@router.get("/site")
def public_site(db: Session = Depends(get_db)) -> dict[str, Any]:
    """The pricing, consultancy information and contact details shown on the public website."""
    return site_content.load(db)


@router.post("/inquiries", status_code=201)
def send_inquiry(body: InquiryIn, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Store a message from the registration / contact form and tell the administrators."""
    ip = request.client.host if request.client else "unknown"
    inquiry_limiter.check(f"inquiry:{ip}", INQUIRY_LIMIT, INQUIRY_WINDOW_SECONDS)
    if body.website:  # a bot filled the hidden field: pretend success, store nothing
        return {"ok": True}
    row = Inquiry(name=body.name, email=str(body.email).lower(), phone=body.phone, message=body.message, ip_address=ip[:64])
    db.add(row)
    db.flush()
    notify_admins(db, "New registration message", f"{row.name} sent a message.", "info", "inquiries")
    db.commit()
    return {"ok": True}
