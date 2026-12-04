import csv
import io
import json
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import Select, String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import AuditLog, User
from app.routers.deps import require_admin
from app.schemas.schemas import AuditOut
from app.services import audit, audit_catalog
from app.services.csv_export import cell as _cell
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/audit-logs", tags=["audit"])

EXPORT_LIMIT = 10_000  # rows per CSV export; the response says when it was cut short


class AuditFilters:
    """Query filters shared by the list, facets and CSV export.

    ``date_from`` / ``date_to`` are whole days in the viewer's own time zone: ``tz_offset`` is the viewer's offset from UTC in
    minutes (e.g. 330 for India), so "today" means the viewer's today, not the UTC day."""

    def __init__(
        self,
        q: str | None = None, category: str | None = None, action: str | None = None, attention: bool = False,
        entity_type: str | None = None, entity_id: str | None = None, user_id: int | None = None,
        date_from: date | None = None, date_to: date | None = None, tz_offset: int = Query(0, ge=-840, le=840),
    ) -> None:
        if category and category not in audit_catalog.CATEGORIES:
            raise AppError(422, "VALIDATION_ERROR", f"Unknown category '{category}'.")
        self.q, self.category, self.action, self.attention = q, category, action, attention
        self.entity_type, self.entity_id, self.user_id = entity_type, entity_id, user_id
        self.date_from, self.date_to, self.tz_offset = date_from, date_to, tz_offset

    def apply(self, stmt: Select[Any]) -> Select[Any]:
        if self.q and self.q.strip():
            like = f"%{self.q.strip()}%"
            stmt = stmt.where(or_(
                AuditLog.action.ilike(like), AuditLog.entity_id == self.q.strip(), AuditLog.ip_address.ilike(like),
                AuditLog.user_id.in_(select(User.id).where(User.username.ilike(like))),
                # also the recorded details, e.g. the name tried in a failed sign-in (no account is attached to those)
                cast(AuditLog.new_values, String).ilike(like), cast(AuditLog.old_values, String).ilike(like),
            ))
        if self.category:
            if self.category == "other":
                stmt = stmt.where(~AuditLog.action.in_(list(audit_catalog.CATALOG)))
            else:
                stmt = stmt.where(AuditLog.action.in_(audit_catalog.actions_in(self.category)))
        if self.action:
            stmt = stmt.where(AuditLog.action.in_([a.strip() for a in self.action.split(",") if a.strip()]))
        if self.attention:
            stmt = stmt.where(AuditLog.action.in_(audit_catalog.attention_actions()))
        if self.entity_type:
            stmt = stmt.where(AuditLog.entity_type == self.entity_type)
        if self.entity_id:
            stmt = stmt.where(AuditLog.entity_id == self.entity_id)
        if self.user_id:
            stmt = stmt.where(AuditLog.user_id == self.user_id)
        shift = timedelta(minutes=self.tz_offset)
        if self.date_from:
            stmt = stmt.where(AuditLog.created_at >= datetime.combine(self.date_from, time.min) - shift)
        if self.date_to:
            stmt = stmt.where(AuditLog.created_at <= datetime.combine(self.date_to, time.max) - shift)
        return stmt

    def describe(self) -> dict[str, Any]:
        return {k: v for k, v in {
            "q": self.q, "category": self.category, "action": self.action, "attention": self.attention or None,
            "entity_type": self.entity_type, "entity_id": self.entity_id, "user_id": self.user_id,
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat() if self.date_to else None,
        }.items() if v}


@router.get("")
def list_audit_logs(
    f: AuditFilters = Depends(), page: PageParams = Depends(), db: Session = Depends(get_db), _: User = Depends(require_admin),
) -> dict:
    return paginate(db, f.apply(select(AuditLog).order_by(AuditLog.id.desc())), page, AuditOut)


@router.get("/facets")
def facets(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    """What actually exists in the log, for the filter dropdowns (never offers an option that would return nothing)."""
    actions: list[dict[str, Any]] = []
    for action, n in db.execute(select(AuditLog.action, func.count(AuditLog.id)).group_by(AuditLog.action).order_by(AuditLog.action)).all():
        category, label, attention = audit_catalog.describe(action)
        actions.append({"action": action, "label": label, "category": category, "attention": attention, "count": n})
    users = [
        {"id": uid, "username": name, "count": n}
        for uid, name, n in db.execute(
            select(User.id, User.username, func.count(AuditLog.id)).join(AuditLog, AuditLog.user_id == User.id)
            .group_by(User.id, User.username).order_by(User.username)
        ).all()
    ]
    counts: dict[str, int] = {}
    for a in actions:
        counts[a["category"]] = counts.get(a["category"], 0) + a["count"]
    return {
        "actions": actions, "users": users,
        "categories": [{"id": k, "label": v, "count": counts.get(k, 0)} for k, v in audit_catalog.CATEGORIES.items() if counts.get(k)],
        "total": sum(counts.values()),
    }


@router.get("/export")
def export_csv(
    request: Request, f: AuditFilters = Depends(), db: Session = Depends(get_db), admin: User = Depends(require_admin),
) -> Response:
    """CSV of the filtered log (newest first, at most ``EXPORT_LIMIT`` rows). The export itself is recorded in the log."""
    rows = list(db.execute(f.apply(select(AuditLog).order_by(AuditLog.id.desc())).limit(EXPORT_LIMIT + 1)).unique().scalars())
    truncated = len(rows) > EXPORT_LIMIT
    rows = rows[:EXPORT_LIMIT]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([
        "time_utc", "user", "action", "description", "category", "record_type", "record_id", "ip_address", "user_agent", "before", "after",
    ])
    for r in rows:
        category, label, _ = audit_catalog.describe(r.action)
        w.writerow([_cell(x) for x in (
            r.created_at.isoformat(), r.username or "", r.action, label, category, r.entity_type or "", r.entity_id or "",
            r.ip_address or "", r.user_agent or "",
            json.dumps(r.old_values, default=str) if r.old_values else "", json.dumps(r.new_values, default=str) if r.new_values else "",
        )])
    audit.log(db, request, admin, "AUDIT_EXPORTED", "audit_log", None,
              new={"rows": len(rows), "truncated": truncated, "filters": f.describe()})
    db.commit()
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    return Response(
        content="﻿" + out.getvalue(),  # BOM so Excel reads UTF-8
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="activity-log-{stamp}.csv"',
            "X-Export-Rows": str(len(rows)), "X-Export-Truncated": "true" if truncated else "false", "Cache-Control": "no-store",
        },
    )
