from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Notification, User
from app.routers.deps import current_user
from app.schemas.schemas import NotificationOut
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = False, category: str | None = None, page: PageParams = Depends(), db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc())
    if category:
        stmt = stmt.where(Notification.category == category)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    return paginate(db, stmt, page, NotificationOut)


@router.get("/unread-count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    rows = db.execute(
        select(Notification.category, func.count(Notification.id))
        .where(Notification.user_id == user.id, Notification.is_read.is_(False)).group_by(Notification.category)
    ).all()
    by_category = {c: n for c, n in rows}
    latest = db.scalar(select(func.max(Notification.id)).where(Notification.user_id == user.id))
    return {"count": sum(by_category.values()), "by_category": by_category, "latest_id": latest or 0}


@router.post("/read-all")
def read_all(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)).values(is_read=True))
    db.commit()
    return {"count": 0}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:  # other users' notifications look the same as missing ones
        raise AppError(404, "NOT_FOUND", "Notification not found.")
    n.is_read = True
    db.commit()
    return NotificationOut.model_validate(n).model_dump(mode="json")
