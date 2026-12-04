from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User

_SENSITIVE = ("password", "secret", "token", "hash")


def sanitize(values: dict[str, Any] | None) -> dict[str, Any] | None:
    if values is None:
        return None
    return {k: ("***" if any(s in k.lower() for s in _SENSITIVE) else _jsonable(v)) for k, v in values.items()}


def _jsonable(v: Any) -> Any:
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonable(i) for i in v]
    if isinstance(v, dict):
        return {str(k): _jsonable(i) for k, i in v.items()}
    return str(v)


def log(
    db: Session,
    request: Request | None,
    user: User | None,
    action: str,
    entity_type: str | None = None,
    entity_id: Any = None,
    old: dict[str, Any] | None = None,
    new: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            old_values=sanitize(old),
            new_values=sanitize(new),
            ip_address=(request.client.host if request and request.client else None),
            user_agent=(request.headers.get("user-agent", "")[:255] if request else None),
        )
    )
