"""Administrator side of the website: the inbox of registration messages and the editor for pricing and consultancy information."""
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Inquiry, User
from app.routers.deps import require_admin
from app.schemas.schemas import ORM
from app.services import audit, site_content
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api", tags=["website"])

Status = Literal["new", "in_progress", "resolved"]


class InquiryOut(ORM):
    id: int
    name: str
    email: str
    phone: str
    message: str
    status: str
    admin_note: str | None
    created_at: Any
    updated_at: Any


class InquiryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status | None = None
    admin_note: str | None = Field(default=None, max_length=2000)

    @field_validator("admin_note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        return None if v is None else (v.strip() or None)


def _get(db: Session, inquiry_id: int) -> Inquiry:
    row = db.get(Inquiry, inquiry_id)
    if row is None:
        raise AppError(404, "NOT_FOUND", "Message not found.")
    return row


@router.get("/inquiries")
def list_inquiries(
    status: Status | None = None, q: str | None = None, page: PageParams = Depends(), db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    stmt = select(Inquiry).order_by(Inquiry.id.desc())
    if status:
        stmt = stmt.where(Inquiry.status == status)
    if q and q.strip():
        like = f"%{q.strip()[:100]}%"
        stmt = stmt.where(or_(Inquiry.name.ilike(like), Inquiry.email.ilike(like), Inquiry.phone.ilike(like), Inquiry.message.ilike(like)))
    return paginate(db, stmt, page, InquiryOut)


@router.get("/inquiries/count")
def inquiry_count(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    new = db.scalar(select(func.count(Inquiry.id)).where(Inquiry.status == "new")) or 0
    total = db.scalar(select(func.count(Inquiry.id))) or 0
    return {"new": new, "total": total}


@router.patch("/inquiries/{inquiry_id}")
def update_inquiry(
    inquiry_id: int, body: InquiryPatch, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    row = _get(db, inquiry_id)
    old = {"status": row.status, "admin_note": row.admin_note}
    fields = body.model_fields_set
    if "status" in fields and body.status is not None:
        row.status = body.status
    if "admin_note" in fields:
        row.admin_note = body.admin_note
    row.handled_by = admin.id
    new = {"status": row.status, "admin_note": row.admin_note}
    if new != old:
        audit.log(db, request, admin, "INQUIRY_UPDATED", "inquiry", row.id, old={"status": old["status"]}, new={"status": new["status"]})
    db.commit()
    return InquiryOut.model_validate(row).model_dump(mode="json")


@router.delete("/inquiries/{inquiry_id}", status_code=204)
def delete_inquiry(inquiry_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> Response:
    row = _get(db, inquiry_id)
    audit.log(db, request, admin, "INQUIRY_DELETED", "inquiry", row.id)
    db.delete(row)
    db.commit()
    return Response(status_code=204)


@router.get("/site-content")
def get_site_content(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    return {"values": site_content.load(db), "defaults": site_content.defaults()}


@router.put("/site-content")
def put_site_content(
    body: site_content.SiteDoc, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    """Replace the public pricing, consultancy information and contact details. Every field is validated on the server."""
    before = site_content.load(db)
    values = site_content.save(db, body, admin.id)
    if values != before:
        sections = [k for k in values if values[k] != before.get(k)]
        audit.log(db, request, admin, "SITE_CONTENT_UPDATED", "site", None, new={"sections": sections})
    db.commit()
    return {"values": values, "defaults": site_content.defaults()}
