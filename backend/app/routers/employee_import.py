# ruff: noqa: E501 - long lines here are response payloads and messages
"""Bulk employee import (CSV / Excel): template download, preview (saves nothing) and import."""
import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.database.session import get_db
from app.models import Consultancy, Role, User
from app.routers.deps import current_user
from app.services import audit, events
from app.services import employee_import as imp
from app.services.access import consultancy_id_for

router = APIRouter(prefix="/api/employees/import", tags=["employee-import"])

Duplicates = Literal["skip", "import"]
SKIPPED_SHOWN = 200


def importer(user: User = Depends(current_user)) -> User:
    if user.role not in (Role.ADMIN, Role.CONSULTANCY):
        raise AppError(403, "FORBIDDEN", "Importing is for administrators and consultancies. Individual users add their own profile.")
    return user


def _owner(db: Session, user: User, consultancy_id: int | None) -> Consultancy:
    if user.role == Role.CONSULTANCY:
        cid = consultancy_id_for(db, user)
        owner = db.get(Consultancy, cid) if cid is not None else None
        if owner is None:
            raise AppError(403, "FORBIDDEN", "Consultancy account is not configured.")
        return owner
    if consultancy_id is None:
        raise AppError(422, "OWNER_REQUIRED", "Choose the consultancy these employees belong to.")
    owner = db.get(Consultancy, consultancy_id)
    if owner is None:
        raise AppError(422, "INVALID_OWNER", "Unknown consultancy.")
    return owner


def _read(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_size
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "FILE_TOO_LARGE", f"The file is larger than {limit // (1024 * 1024)} MB.")
    return data


@router.get("/template")
def template(format: Literal["csv", "xlsx"] = "xlsx", user: User = Depends(importer)) -> Response:
    """A file with the right column headings and two example rows (administrators also get Employee ID and company)."""
    header, rows = imp.template_rows(user.role == Role.ADMIN)
    if format == "csv":
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(header)
        w.writerows(rows)
        return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="employee-import-template.csv"'})
    from openpyxl import Workbook  # noqa: PLC0415

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Employees"
    ws.append(header)
    for row in rows:
        ws.append(row)
    for col in ws.columns:  # readable widths
        ws.column_dimensions[col[0].column_letter].width = max(14, len(str(col[0].value)) + 4)
    # Keep phone numbers, IDs and dates as text so Excel does not turn them into numbers or its own date format.
    for col in ws.iter_cols(min_row=2):
        for c in col:
            c.number_format = "@"
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="employee-import-template.xlsx"'})


@router.post("/preview")
def preview(
    file: UploadFile = File(...), consultancy_id: int | None = Form(None), duplicates: Duplicates = Form("skip"),
    db: Session = Depends(get_db), user: User = Depends(importer),
) -> dict:
    """Judge every row of the file without saving anything."""
    owner = _owner(db, user, consultancy_id)
    parsed = imp.parse_upload(file.filename or "", _read(file))
    results = imp.judge_rows(db, user, parsed, owner.id, duplicates)
    return {
        "filename": file.filename, "consultancy": {"id": owner.id, "name": owner.name}, "counts": imp.counts(results),
        "columns": {"recognised": parsed.recognised, "ignored": parsed.ignored},
        "rows": [r.public() for r in results],
    }


@router.post("")
def import_employees(
    request: Request, file: UploadFile = File(...), consultancy_id: int | None = Form(None), duplicates: Duplicates = Form("skip"),
    db: Session = Depends(get_db), user: User = Depends(importer),
) -> dict:
    """Save every row that passes. Rows with errors (and skipped repeats) are left out and reported."""
    owner = _owner(db, user, consultancy_id)
    parsed = imp.parse_upload(file.filename or "", _read(file))
    results = imp.judge_rows(db, user, parsed, owner.id, duplicates)
    summary = imp.counts(results)
    if summary["importable"] == 0:
        raise AppError(422, "NOTHING_TO_IMPORT", "None of the rows can be imported. Run the preview, fix the errors, and try again.", summary)
    created = imp.save(db, user, results, owner.id)
    for emp in created:
        audit.log(db, request, user, "EMPLOYEE_CREATED", "employee", emp.id, new={"full_name": emp.full_name, "via": "import"})
    audit.log(db, request, user, "EMPLOYEES_IMPORTED", "consultancy", owner.id,
              new={"file": file.filename, "created": len(created), "skipped": summary["total"] - len(created), "consultancy": owner.name})
    events.employees_imported(db, user, owner, len(created))
    db.commit()
    skipped = [r.public() for r in results if r.status in ("error", "duplicate")]
    return {
        "created": len(created), "skipped": len(skipped), "counts": summary, "employee_ids": [e.id for e in created],
        "skipped_rows": [{"row": s["row"], "name": s["values"].get("full_name"), "status": s["status"], "messages": s["messages"]} for s in skipped[:SKIPPED_SHOWN]],
    }

