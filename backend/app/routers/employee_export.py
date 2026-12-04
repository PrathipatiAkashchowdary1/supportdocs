"""Bulk employee export for administrators (CSV or Excel).

One row per employment term (an employee with no term gets one row). The first columns use the same headings as the import template,
so a file exported here can be edited and imported into another consultancy. Date of birth, address and salary are only included
when asked for, and asking for them is recorded as an event that needs attention in the activity log.
"""
import io
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Employee, EmployeeTerm, User
from app.routers.deps import require_admin
from app.services import audit
from app.services.csv_export import build, cell

router = APIRouter(prefix="/api/employees/export", tags=["employee-export"])

EXPORT_LIMIT = 10_000  # rows per file; the response says when it was cut short
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Same headings as the import template come first, so the file round-trips.
BASE_COLUMNS = [
    "full_name", "employee_code", "email", "phone", "gender", "designation", "department", "employment_status",
    "joining_date", "leaving_date", "employment_type", "company",
    "owner", "term_number", "added_utc", "employee_ref",
]
PERSONAL_COLUMNS = ["date_of_birth", "address", "salary"]


def _iso(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


def _day(d: date | None) -> str:
    return d.isoformat() if d else ""


def _select(
    db: Session, consultancy_id: int | None, company_id: int | None, status: str | None, q: str | None,
    date_from: date | None, date_to: date | None, tz_offset: int,
) -> Any:
    stmt = select(Employee).options(selectinload(Employee.terms).selectinload(EmployeeTerm.company)).order_by(Employee.id)
    if consultancy_id:
        stmt = stmt.where(Employee.consultancy_id == consultancy_id)
    if company_id:
        stmt = stmt.where(Employee.id.in_(select(EmployeeTerm.employee_id).where(EmployeeTerm.company_id == company_id)))
    if status:
        stmt = stmt.where(Employee.employment_status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Employee.full_name.ilike(like), Employee.employee_code.ilike(like), Employee.email.ilike(like)))
    shift = timedelta(minutes=tz_offset)
    if date_from:
        stmt = stmt.where(Employee.created_at >= datetime.combine(date_from, time.min) - shift)
    if date_to:
        stmt = stmt.where(Employee.created_at <= datetime.combine(date_to, time.max) - shift)
    return stmt


def _rows(employees: list[Employee], company_id: int | None, personal: bool) -> list[list[Any]]:
    out: list[list[Any]] = []
    for e in employees:
        terms: list[EmployeeTerm | None] = [t for t in e.terms if not company_id or t.company_id == company_id] or [None]
        for t in terms:
            row: list[Any] = [
                e.full_name,
                (t.employee_code if t and t.employee_code else None) or e.employee_code or "",
                e.email or "", e.phone or "", e.gender or "",
                (t.designation if t and t.designation else None) or e.designation or "",
                (t.department if t and t.department else None) or e.department or "",
                e.employment_status,
                _day(t.joining_date) if t else "", _day(t.leaving_date) if t else "", (t.employment_type or "") if t else "",
                (t.company_name or "") if t else "",
                e.consultancy_name or "Individual user", t.term_number if t else "", _iso(e.created_at), e.id,
            ]
            if personal:
                row += [_day(e.date_of_birth), e.address or "", (t.salary if t and t.salary is not None else "")]
            out.append(row)
    return out


def _xlsx(header: list[str], rows: list[list[Any]]) -> bytes:
    from openpyxl import Workbook  # noqa: PLC0415

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Employees"
    ws.append(header)
    for r in rows:
        # Text goes through the same formula guard as CSV; salary stays a number so it can be summed.
        ws.append([v if isinstance(v, (int, Decimal)) and not isinstance(v, bool) else cell(v) for v in r])
    for col in ws.columns:
        width = max((len(str(c.value)) for c in col[:200] if c.value is not None), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(48, max(12, width + 2))
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("")
def export_employees(
    request: Request,
    format: Literal["csv", "xlsx"] = "xlsx",
    include_personal: bool = False,
    consultancy_id: int | None = Query(None, ge=1), company_id: int | None = Query(None, ge=1),
    status: str | None = Query(None, max_length=32), q: str | None = Query(None, max_length=100),
    date_from: date | None = None, date_to: date | None = None, tz_offset: int = Query(0, ge=-840, le=840),
    db: Session = Depends(get_db), admin: User = Depends(require_admin),
) -> Response:
    """Every matching employee with their terms, in employee order (at most ``EXPORT_LIMIT`` rows). Recorded in the activity log."""
    if date_from and date_to and date_from > date_to:
        raise AppError(422, "VALIDATION_ERROR", "'From' must not be after 'To'.")
    stmt = _select(db, consultancy_id, company_id, status, q, date_from, date_to, tz_offset)
    employees = list(db.execute(stmt.limit(EXPORT_LIMIT + 1)).unique().scalars())
    rows = _rows(employees[:EXPORT_LIMIT], company_id, include_personal)
    truncated = len(employees) > EXPORT_LIMIT or len(rows) > EXPORT_LIMIT
    rows = rows[:EXPORT_LIMIT]
    header = BASE_COLUMNS + (PERSONAL_COLUMNS if include_personal else [])

    filters = {k: v for k, v in {
        "consultancy_id": consultancy_id, "company_id": company_id, "status": status, "q": q,
        "date_from": date_from.isoformat() if date_from else None, "date_to": date_to.isoformat() if date_to else None,
    }.items() if v}
    audit.log(
        db, request, admin, "EMPLOYEES_EXPORTED_PERSONAL" if include_personal else "EMPLOYEES_EXPORTED", "report", "employees_full",
        new={"rows": len(rows), "truncated": truncated, "format": format, "personal_data": include_personal, "filters": filters},
    )
    db.commit()

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    headers = {
        "Content-Disposition": f'attachment; filename="employees-full-{stamp}.{format}"',
        "X-Export-Rows": str(len(rows)), "X-Export-Truncated": "true" if truncated else "false", "Cache-Control": "no-store",
    }
    if format == "csv":
        return Response(build(header, rows), media_type="text/csv; charset=utf-8", headers=headers)
    return Response(_xlsx(header, rows), media_type=XLSX, headers=headers)
