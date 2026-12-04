"""Request status transitions, status history and in-app notifications (single place for all three)."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LetterRequest, Notification, RequestStatus, RequestStatusHistory, Role, User
from app.services import app_settings

# Statuses that are still being worked on (before / without a generated letter).
PRE_APPROVAL = {
    RequestStatus.SUBMITTED, RequestStatus.PENDING_ADMIN, RequestStatus.ASSIGNED,
    RequestStatus.VALIDATING, RequestStatus.UNDER_REVIEW,
}
OPEN_STATUSES = PRE_APPROVAL | {RequestStatus.APPROVED, RequestStatus.REGENERATION_REQUESTED}
# Only an approved request (or one already approved and sent for regeneration) may produce a PDF.
GENERATABLE = {RequestStatus.APPROVED, RequestStatus.REGENERATION_REQUESTED}


def record(db: Session, req: LetterRequest, new: RequestStatus, actor: User | None, note: str | None = None,
           initial: bool = False) -> None:
    """Move ``req`` to ``new`` and append a history row (``initial`` = the creation entry, no previous status)."""
    old = None if initial else req.status
    req.status = new
    db.add(RequestStatusHistory(
        request_id=req.id, from_status=old.value if old else None, to_status=new.value,
        actor_user_id=actor.id if actor else None, note=note,
    ))


def notify(
    db: Session, user_id: int, title: str, message: str | None = None, kind: str = "info", link: str | None = None,
    category: str = "general", coalesce: bool = False,
) -> None:
    """Create an in-app notification. With ``coalesce``, a still-unread notification with the same title and link
    raised in the last few minutes is refreshed instead of adding another (used for chatty events like edits)."""
    window = app_settings.current().coalesce_minutes
    if coalesce and window > 0:
        same_link = Notification.link == link if link is not None else Notification.link.is_(None)
        existing = db.execute(
            select(Notification).where(
                Notification.user_id == user_id, Notification.title == title, same_link, Notification.is_read.is_(False),
                Notification.created_at >= datetime.now(UTC) - timedelta(minutes=window),
            ).order_by(Notification.id.desc()).limit(1)
        ).scalars().first()
        if existing is not None:
            existing.message, existing.kind, existing.created_at = message, kind, datetime.now(UTC)
            return
    db.add(Notification(user_id=user_id, title=title, message=message, kind=kind, link=link, category=category))


def notify_admins(
    db: Session, title: str, message: str | None = None, kind: str = "info", link: str | None = None,
    category: str = "general", exclude: int | None = None, coalesce: bool = False,
) -> None:
    for uid in db.execute(select(User.id).where(User.role == Role.ADMIN, User.is_active.is_(True))).scalars():
        if uid != exclude:
            notify(db, uid, title, message, kind, link, category, coalesce)
