"""Reports and data export.

Everything here goes through the same ownership rules as the rest of the app (``services.access``): an administrator sees all
data, a consultancy only its own employees, an employee only themselves. Exports are CSV, formula-safe, capped, and recorded in
the activity log.
"""
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Company, Consultancy, Employee, Letter, LetterRequest, RequestStatus, Role, User
from app.routers.dashboard import APPROVED, PENDING, UNDER_REVIEW
from app.routers.deps import current_user
from app.services import audit
from app.services.access import scoped_employees, scoped_letters, scoped_requests
from app.services.csv_export import build

router = APIRouter(prefix="/api/reports", tags=["reports"])

EXPORT_LIMIT = 10_000  # rows per CSV; the response says when it was cut short
COMPLETED = [RequestStatus.GENERATED, RequestStatus.AVAILABLE]
COMPLETED_VALUES = {s.value for s in COMPLETED}
OPEN = [*PENDING, *UNDER_REVIEW, *APPROVED]


def _utc(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; everything is stored as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _value(status: Any) -> str:
    return str(status.value if hasattr(status, "value") else status)


class ReportFilters:
    """Filters shared by the summary and the exports.

    ``date_from`` / ``date_to`` are whole days in the viewer's own time zone (``tz_offset`` = minutes ahead of UTC, e.g. 330 for India).
    The date applies to when a request was made, a document was generated, or an employee was added.
    ``consultancy_id`` narrows an administrator's view; for everyone else the ownership rules already decide what is visible."""

    def __init__(
        self,
        date_from: date | None = None, date_to: date | None = None, tz_offset: int = Query(0, ge=-840, le=840),
        letter_type: str | None = None, status: str | None = None, consultancy_id: int | None = None,
    ) -> None:
        if date_from and date_to and date_from > date_to:
            raise AppError(422, "VALIDATION_ERROR", "'From' must not be after 'To'.")
        if status and status not in {s.value for s in RequestStatus}:
            raise AppError(422, "VALIDATION_ERROR", f"Unknown status '{status}'.")
        self.date_from, self.date_to, self.tz_offset = date_from, date_to, tz_offset
        self.letter_type, self.status, self.consultancy_id = (letter_type or None), (status or None), consultancy_id

    def window(self, stmt: Select[Any], column: Any) -> Select[Any]:
        shift = timedelta(minutes=self.tz_offset)
        if self.date_from:
            stmt = stmt.where(column >= datetime.combine(self.date_from, time.min) - shift)
        if self.date_to:
            stmt = stmt.where(column <= datetime.combine(self.date_to, time.max) - shift)
        return stmt

    def _owner(self, stmt: Select[Any], user: User, employee_col: Any) -> Select[Any]:
        if self.consultancy_id and user.role == Role.ADMIN:
            stmt = stmt.where(employee_col.in_(select(Employee.id).where(Employee.consultancy_id == self.consultancy_id)))
        return stmt

    def requests(self, db: Session, user: User) -> Select[Any]:
        stmt = self.window(scoped_requests(db, user), LetterRequest.requested_at)
        if self.letter_type:
            stmt = stmt.where(LetterRequest.letter_type == self.letter_type)
        if self.status:
            stmt = stmt.where(LetterRequest.status == RequestStatus(self.status))
        return self._owner(stmt, user, LetterRequest.employee_id)

    def letters(self, db: Session, user: User) -> Select[Any]:
        stmt = self.window(scoped_letters(db, user), Letter.generated_at)
        if self.letter_type:
            stmt = stmt.where(Letter.letter_type == self.letter_type)
        return self._owner(stmt, user, Letter.employee_id)

    def employees(self, db: Session, user: User) -> Select[Any]:
        stmt = self.window(scoped_employees(db, user), Employee.created_at)
        if self.consultancy_id and user.role == Role.ADMIN:
            stmt = stmt.where(Employee.consultancy_id == self.consultancy_id)
        return stmt

    def describe(self) -> dict[str, Any]:
        return {k: v for k, v in {
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat() if self.date_to else None,
            "letter_type": self.letter_type, "status": self.status, "consultancy_id": self.consultancy_id,
        }.items() if v}


def _local_month(dt: datetime, offset: int) -> str:
    return (_utc(dt) + timedelta(minutes=offset)).strftime("%Y-%m")


def _months_between(first: str, last: str) -> list[str]:
    y, m = int(first[:4]), int(first[5:])
    ly, lm = int(last[:4]), int(last[5:])
    out: list[str] = []
    while (y, m) <= (ly, lm):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


@router.get("/summary")
def summary(f: ReportFilters = Depends(), db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """Counts and trends for the filtered period, limited to what the caller may see."""
    sub = f.requests(db, user).order_by(None).subquery()

    by_status: dict[str, int] = {_value(s): n for s, n in db.execute(select(sub.c.status, func.count()).group_by(sub.c.status))}

    type_rows: dict[str, dict[str, int]] = defaultdict(lambda: {"requests": 0, "completed": 0})
    for ltype, status, n in db.execute(select(sub.c.letter_type, sub.c.status, func.count()).group_by(sub.c.letter_type, sub.c.status)):
        type_rows[ltype]["requests"] += n
        if _value(status) in COMPLETED_VALUES:
            type_rows[ltype]["completed"] += n
    by_type: list[dict[str, Any]] = sorted(
        ({"letter_type": k, **v} for k, v in type_rows.items()), key=lambda x: (-x["requests"], x["letter_type"]))

    # Per month in the viewer's time zone (done here because date functions differ between databases).
    months: dict[str, dict[str, int]] = defaultdict(lambda: {"requests": 0, "completed": 0})
    for requested_at, status in db.execute(select(sub.c.requested_at, sub.c.status)):
        bucket = months[_local_month(requested_at, f.tz_offset)]
        bucket["requests"] += 1
        if _value(status) in COMPLETED_VALUES:
            bucket["completed"] += 1
    by_month: list[dict[str, Any]] = []
    if months:
        keys = _months_between(min(months), max(months))[-24:]
        by_month = [{"month": k, **months.get(k, {"requests": 0, "completed": 0})} for k in keys]

    # Turnaround: from the request being made to its first document being generated.
    first = select(Letter.request_id, func.min(Letter.generated_at).label("generated_at")).group_by(Letter.request_id).subquery()
    hours = [
        max(0.0, (_utc(done) - _utc(asked)).total_seconds() / 3600)
        for asked, done in db.execute(select(sub.c.requested_at, first.c.generated_at).join(first, first.c.request_id == sub.c.id))
    ]

    letters_sub = f.letters(db, user).order_by(None).subquery()
    documents = db.scalar(select(func.count()).select_from(letters_sub)) or 0

    result: dict[str, Any] = {
        "filters": f.describe(),
        "totals": {
            "requests": sum(by_status.values()),
            "completed": sum(by_status.get(s, 0) for s in COMPLETED_VALUES),
            "open": sum(by_status.get(s.value, 0) for s in OPEN),
            "rejected": by_status.get(RequestStatus.REJECTED.value, 0),
            "cancelled": by_status.get(RequestStatus.CANCELLED.value, 0),
            "documents": documents,
        },
        "by_status": [{"status": k, "count": v} for k, v in sorted(by_status.items(), key=lambda kv: (-kv[1], kv[0]))],
        "by_type": by_type,
        "by_month": by_month,
        "turnaround": {
            "count": len(hours),
            "average_hours": round(sum(hours) / len(hours), 1) if hours else None,
            "median_hours": round(median(hours), 1) if hours else None,
        },
        "by_consultancy": None,
        "by_company": None,
    }

    if user.role == Role.ADMIN:
        names = dict(db.execute(select(Consultancy.id, Consultancy.name)).all())
        per: dict[int | None, dict[str, int]] = defaultdict(lambda: {"requests": 0, "completed": 0})
        rows = db.execute(
            select(Employee.consultancy_id, sub.c.status, func.count()).join(Employee, Employee.id == sub.c.employee_id)
            .group_by(Employee.consultancy_id, sub.c.status)
        )
        for cid, status, n in rows:
            per[cid]["requests"] += n
            if _value(status) in COMPLETED_VALUES:
                per[cid]["completed"] += n
        result["by_consultancy"] = sorted(
            ({"id": cid, "name": names.get(cid, "Individual employees") if cid else "Individual employees", **v} for cid, v in per.items()),
            key=lambda x: (-x["requests"], x["name"]),
        )
        company_rows = db.execute(
            select(Company.name, func.count()).select_from(letters_sub).join(Company, Company.id == letters_sub.c.company_id)
            .group_by(Company.name).order_by(func.count().desc(), Company.name)
        )
        result["by_company"] = [{"name": n, "documents": c} for n, c in company_rows]
    return result


# ------------------------------------------------------------------------------------------------ exports
Built = tuple[list[str], list[list[Any]], bool]


def _iso(dt: datetime | None) -> str:
    return _utc(dt).isoformat() if dt else ""


def _requests_csv(db: Session, user: User, f: ReportFilters) -> Built:
    found = list(db.execute(f.requests(db, user).order_by(LetterRequest.id.desc()).limit(EXPORT_LIMIT + 1)).unique().scalars())
    truncated, found = len(found) > EXPORT_LIMIT, found[:EXPORT_LIMIT]
    users: dict[int, str] = {}
    numbers: dict[int, str] = {}
    if found:
        users = dict(db.execute(select(User.id, User.username).where(User.id.in_({r.requested_by_user_id for r in found}))).all())
        query = select(Letter.request_id, Letter.letter_number).where(Letter.request_id.in_([r.id for r in found])).order_by(Letter.id)
        numbers = {rid: number for rid, number in db.execute(query)}  # the newest document of a request wins
    rows = [[
        r.request_number, r.employee.employee_code, r.employee_name, r.employee.consultancy_name or "", r.letter_type, r.status.value,
        _iso(r.requested_at), users.get(r.requested_by_user_id, ""), r.assigned_company_name or "", r.assigned_template_name or "",
        r.letter_date.isoformat() if r.letter_date else "", numbers.get(r.id, ""),
    ] for r in found]
    header = [
        "request_number", "employee_code", "employee", "consultancy", "document_type", "status", "requested_utc", "requested_by",
        "company", "template", "document_date", "document_number",
    ]
    return header, rows, truncated


def _documents_csv(db: Session, user: User, f: ReportFilters) -> Built:
    found = list(db.execute(f.letters(db, user).order_by(Letter.id.desc()).limit(EXPORT_LIMIT + 1)).unique().scalars())
    truncated, found = len(found) > EXPORT_LIMIT, found[:EXPORT_LIMIT]
    req_numbers: dict[int, str] = {}
    if found:
        query = select(LetterRequest.id, LetterRequest.request_number).where(LetterRequest.id.in_({d.request_id for d in found}))
        req_numbers = dict(db.execute(query).all())
    rows = [[
        d.letter_number, req_numbers.get(d.request_id, ""), d.employee.employee_code, d.employee_name, d.letter_type, d.company_name,
        d.template_name, d.template_version, d.letter_date.isoformat(), _iso(d.generated_at), d.status.value,
    ] for d in found]
    header = [
        "document_number", "request_number", "employee_code", "employee", "document_type", "company", "template", "template_version",
        "document_date", "generated_utc", "status",
    ]
    return header, rows, truncated


def _employees_csv(db: Session, user: User, f: ReportFilters) -> Built:
    found = list(db.execute(f.employees(db, user).order_by(Employee.id.desc()).limit(EXPORT_LIMIT + 1)).unique().scalars())
    truncated, found = len(found) > EXPORT_LIMIT, found[:EXPORT_LIMIT]
    # Directory fields only: no date of birth, address or pay details leave the system through an export.
    rows = [[
        e.employee_code, e.full_name, e.email, e.phone, e.designation, e.department, e.employment_status,
        e.consultancy_name or "", _iso(e.created_at),
    ] for e in found]
    header = ["employee_code", "name", "email", "phone", "designation", "department", "employment_status", "consultancy", "added_utc"]
    return header, rows, truncated


_BUILDERS: dict[str, Callable[[Session, User, ReportFilters], Built]] = {
    "requests": _requests_csv, "documents": _documents_csv, "employees": _employees_csv,
}


@router.get("/export")
def export_csv(
    request: Request, dataset: str, f: ReportFilters = Depends(), db: Session = Depends(get_db), user: User = Depends(current_user),
) -> Response:
    """CSV of one dataset (newest first, at most ``EXPORT_LIMIT`` rows). The export is recorded in the activity log."""
    if dataset not in _BUILDERS:
        raise AppError(422, "VALIDATION_ERROR", f"Unknown dataset '{dataset}'. Choose one of: {', '.join(_BUILDERS)}.")
    header, rows, truncated = _BUILDERS[dataset](db, user, f)
    details = {"rows": len(rows), "truncated": truncated, "filters": f.describe()}
    audit.log(db, request, user, "REPORT_EXPORTED", "report", dataset, new=details)
    db.commit()
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    return Response(
        content=build(header, rows),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{dataset}-{stamp}.csv"',
            "X-Export-Rows": str(len(rows)), "X-Export-Truncated": "true" if truncated else "false", "Cache-Control": "no-store",
        },
    )
