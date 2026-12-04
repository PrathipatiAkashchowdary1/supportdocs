from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import (
    AuditLog,
    Company,
    Consultancy,
    Employee,
    Letter,
    LetterRequest,
    LetterStatus,
    LetterTemplate,
    RequestStatus,
    Role,
    User,
)
from app.routers.deps import current_user, require_admin
from app.schemas.schemas import AuditOut, EmployeeOut, LetterOut, RequestOut
from app.services.access import scoped_employees, scoped_letters, scoped_requests

router = APIRouter(prefix="/api", tags=["dashboard"])

# "Pending" = waiting for the admin to pick it up; under review / approved are reported separately.
PENDING = [
    RequestStatus.SUBMITTED, RequestStatus.PENDING_ADMIN, RequestStatus.ASSIGNED,
    RequestStatus.VALIDATING, RequestStatus.REGENERATION_REQUESTED,
]
UNDER_REVIEW = [RequestStatus.UNDER_REVIEW]
APPROVED = [RequestStatus.APPROVED]


def _count(db: Session, stmt: Any) -> int:
    return db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()


def _status_counts(db: Session, stmt: Any) -> dict[str, int]:
    sub = stmt.order_by(None).subquery()
    rows = db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all()
    return {(r[0].value if hasattr(r[0], "value") else str(r[0])): r[1] for r in rows}


def _consultancy_activity(db: Session, n: int = 5) -> list[dict]:
    open_states = [*PENDING, *UNDER_REVIEW, *APPROVED]
    rows = db.execute(
        select(
            Consultancy.id, Consultancy.name,
            select(func.count(Employee.id)).where(Employee.consultancy_id == Consultancy.id).scalar_subquery(),
            select(func.count(LetterRequest.id)).where(LetterRequest.requested_by_consultancy_id == Consultancy.id).scalar_subquery(),
            select(func.count(LetterRequest.id)).where(
                LetterRequest.requested_by_consultancy_id == Consultancy.id, LetterRequest.status.in_(open_states)
            ).scalar_subquery(),
        ).where(Consultancy.is_active.is_(True))
    ).all()
    out = [{"id": r[0], "name": r[1], "employees": r[2], "requests": r[3], "open_requests": r[4]} for r in rows]
    return sorted(out, key=lambda x: (-x["requests"], x["name"]))[:n]


def _recent(db: Session, stmt: Any, schema: Any, n: int = 5) -> list[dict]:
    return [schema.model_validate(r).model_dump(mode="json") for r in db.execute(stmt.limit(n)).unique().scalars()]


@router.get("/admin/dashboard")
def admin_dashboard(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    return {
        "stats": {
            "total_users": db.scalar(select(func.count(User.id))),
            "total_consultancies": db.scalar(select(func.count(Consultancy.id))),
            "total_employees": db.scalar(select(func.count(Employee.id))),
            "pending_requests": db.scalar(select(func.count(LetterRequest.id)).where(LetterRequest.status.in_(PENDING))),
            "under_review_requests": db.scalar(select(func.count(LetterRequest.id)).where(LetterRequest.status.in_(UNDER_REVIEW))),
            "approved_requests": db.scalar(select(func.count(LetterRequest.id)).where(LetterRequest.status.in_(APPROVED))),
            "active_consultancies": db.scalar(select(func.count(Consultancy.id)).where(Consultancy.is_active.is_(True))),
            "generated_letters": db.scalar(select(func.count(Letter.id)).where(Letter.status == LetterStatus.AVAILABLE)),
            "active_companies": db.scalar(select(func.count(Company.id)).where(Company.is_active.is_(True))),
            "active_templates": db.scalar(select(func.count(LetterTemplate.id)).where(LetterTemplate.is_active.is_(True))),
        },
        "status_counts": _status_counts(db, select(LetterRequest.status)),
        "pending_queue": _recent(
            db, select(LetterRequest).where(LetterRequest.status.in_([*PENDING, *UNDER_REVIEW, *APPROVED]))
            .order_by(LetterRequest.id), RequestOut, 8),
        "consultancy_activity": _consultancy_activity(db),
        "recent_requests": _recent(db, select(LetterRequest).order_by(LetterRequest.id.desc()), RequestOut),
        "recent_letters": _recent(db, select(Letter).order_by(Letter.id.desc()), LetterOut),
        "recent_employees": _recent(db, select(Employee).order_by(Employee.id.desc()), EmployeeOut),
        "recent_activity": _recent(db, select(AuditLog).order_by(AuditLog.id.desc()), AuditOut, 10),
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """Role-scoped dashboard for USER / CONSULTANCY (admins get the admin payload)."""
    if user.role == Role.ADMIN:
        return admin_dashboard(db, user)
    reqs, letters = scoped_requests(db, user), scoped_letters(db, user)
    return {
        "stats": {
            "total_employees": _count(db, scoped_employees(db, user)),
            "total_requests": _count(db, reqs),
            "pending_requests": _count(db, reqs.where(LetterRequest.status.in_(PENDING))),
            "under_review_requests": _count(db, reqs.where(LetterRequest.status.in_(UNDER_REVIEW))),
            "approved_requests": _count(db, reqs.where(LetterRequest.status.in_(APPROVED))),
            "rejected_requests": _count(db, reqs.where(LetterRequest.status == RequestStatus.REJECTED)),
            "generated_letters": _count(db, reqs.where(LetterRequest.status.in_([RequestStatus.GENERATED, RequestStatus.AVAILABLE]))),
            "available_letters": _count(db, letters),
        },
        "status_counts": _status_counts(db, select(reqs.subquery().c.status)),
        "pending_queue": _recent(
            db, reqs.where(LetterRequest.status.in_([*PENDING, *UNDER_REVIEW, *APPROVED])).order_by(LetterRequest.id), RequestOut, 8),
        "recent_requests": _recent(db, reqs.order_by(LetterRequest.id.desc()), RequestOut),
        "recent_letters": _recent(db, letters.order_by(Letter.id.desc()), LetterOut),
    }
