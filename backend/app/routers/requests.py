import calendar
import uuid
from datetime import date, datetime, time
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import (
    Company,
    Employee,
    EmployeeTerm,
    Letter,
    LetterRequest,
    LetterStatus,
    LetterTemplate,
    RequestStatus,
    RequestStatusHistory,
    Role,
    User,
)
from app.routers.deps import current_user, require_admin
from app.schemas.schemas import (
    ApproveIn,
    AssignIn,
    BatchGenerateIn,
    BulkRequestCreate,
    CheckIn,
    HistoryOut,
    LetterOut,
    PayslipBatchGenerateIn,
    RejectIn,
    RequestCreate,
    RequestOut,
    RequestPatch,
    ValidationOut,
)
from app.services import app_settings, audit, documents, events, plans, workflow
from app.services.access import consultancy_id_for, get_employee_or_404, get_request_or_404, scoped_requests
from app.services.numbering import next_number
from app.services.pagination import PageParams, paginate
from app.services.payslips import MAX_PAYSLIP_MONTHS, month_calendar_days, month_range, month_working_days

router = APIRouter(prefix="/api/letter-requests", tags=["letter-requests"])

OPEN_STATUSES = workflow.OPEN_STATUSES
GENERATABLE = workflow.GENERATABLE  # approval gate: enforced here, on the server


def _require_approved(req: LetterRequest) -> None:
    if req.status not in GENERATABLE:
        if req.status in workflow.PRE_APPROVAL:
            raise AppError(409, "NOT_APPROVED", f"A request in status {req.status.value} cannot be generated. It must be approved first.")
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be generated.")


def _out(r: LetterRequest) -> dict:
    return RequestOut.model_validate(r).model_dump(mode="json")


def _build_request(db: Session, http: Request, user: User, body: RequestCreate, batch_id: str | None = None) -> LetterRequest:
    """Validate ownership + inputs and create one PENDING_ADMIN request (shared by single and bulk submission)."""
    if user.role != Role.ADMIN and body.params and body.params.get("revised_salary") not in (None, ""):
        raise AppError(403, "FIELD_LOCKED", "Only an administrator can set the revised salary.")
    emp = get_employee_or_404(db, user, body.employee_id)  # ownership enforced here
    term = db.get(EmployeeTerm, body.employee_term_id)
    if term is None or term.employee_id != emp.id:
        raise AppError(422, "INVALID_TERM", "The selected term does not belong to this employee.")
    exists = db.execute(
        select(LetterTemplate.id).where(LetterTemplate.letter_type == body.letter_type, LetterTemplate.is_active.is_(True)).limit(1)
    ).first()
    if not exists:
        raise AppError(422, "INVALID_LETTER_TYPE", "That letter type is not available.")
    if user.role != Role.ADMIN:
        blocked = plans.check_request(term.plan_code, term.payment_status, body.letter_type)
        if blocked:
            raise AppError(403 if blocked[0] == "NOT_IN_PLAN" else 409, blocked[0], blocked[1])
    if body.requested_template_id is not None:
        t = db.get(LetterTemplate, body.requested_template_id)
        if t is None or t.letter_type != body.letter_type:
            raise AppError(422, "INVALID_TEMPLATE", "Invalid requested template.")
    if user.role != Role.ADMIN and app_settings.current().block_incomplete:
        # Policy (Settings): refuse requests whose data the requester can still complete. Admin-only gaps (Employee ID,
        # company) never block, because the requester cannot fix them.
        _, _, gaps = documents.input_gaps(db, emp, term, body.letter_type, {}, {})
        fixable = [g["field"] for g in gaps if g["category"] != "admin"]
        if fixable:
            raise AppError(422, "INCOMPLETE_INFORMATION",
                           "Complete the missing employee or term details before requesting this document.", fixable)
    req = LetterRequest(
        request_number=next_number(db, "REQ"), employee_id=emp.id, employee_term_id=term.id,
        requested_by_user_id=user.id,
        requested_by_consultancy_id=consultancy_id_for(db, user),
        letter_type=body.letter_type, requested_template_id=body.requested_template_id,
        status=RequestStatus.PENDING_ADMIN, params=body.params, batch_id=batch_id,
    )
    db.add(req)
    db.flush()
    workflow.record(db, req, RequestStatus.PENDING_ADMIN, user, "Request submitted", initial=True)
    audit.log(db, http, user, "LETTER_REQUESTED", "letter_request", req.id,
              new={"request_number": req.request_number, "employee_id": emp.id, "term": term.term_number,
                   "letter_type": body.letter_type, "batch_id": batch_id})
    return req


@router.post("", status_code=201)
def create_request(
    body: RequestCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    req = _build_request(db, request, user, body)
    events.request_submitted(db, req, user)
    db.commit()
    db.refresh(req)
    return _out(req)


@router.post("/bulk", status_code=201)
def create_requests_bulk(
    body: BulkRequestCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    """Submit many letter requests at once. Each item is validated independently (own savepoint), so one bad
    item never blocks the rest; the response reports per-item results."""
    batch_id = str(uuid.uuid4())
    results: list[dict[str, Any]] = []
    created = 0
    for idx, item in enumerate(body.items):
        try:
            with db.begin_nested():
                req = _build_request(db, request, user, item, batch_id)
            created += 1
            results.append({"index": idx, "success": True, "request": _out(req)})
        except AppError as exc:
            results.append({"index": idx, "success": False, "error": {"code": exc.code, "message": exc.message}})
    if created == 0:
        db.rollback()
        raise AppError(422, "BULK_ALL_FAILED", "None of the requests could be submitted.", results)
    audit.log(db, request, user, "LETTER_BATCH_SUBMITTED", "letter_batch", batch_id,
              new={"total": len(body.items), "created": created, "failed": len(body.items) - created})
    events.batch_submitted(db, user, created)
    db.commit()
    return {"batch_id": batch_id, "total": len(body.items), "created": created, "failed": len(body.items) - created,
            "results": results}


@router.post("/check")
def check_requests(body: CheckIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """Pre-submission check for the request wizard: what information is still missing for each document?

    Read-only. Each item is ownership-checked like a real submission. Values an administrator supplies per request
    (payslip month, revised salary, ...) are not reported as missing.
    """
    templates: dict[tuple[int, str], LetterTemplate | None] = {}
    placeholders: dict[int, list[str]] = {}
    results: list[dict[str, Any]] = []
    for idx, item in enumerate(body.items):
        try:
            emp = get_employee_or_404(db, user, item.employee_id)
            term = db.get(EmployeeTerm, item.employee_term_id)
            if term is None or term.employee_id != emp.id:
                raise AppError(422, "INVALID_TERM", "The selected term does not belong to this employee.")
            company, tpl, missing = documents.input_gaps(db, emp, term, item.letter_type, templates, placeholders)
            results.append({
                "index": idx, "ok": not missing, "missing_fields": missing,
                "company_assigned": company is not None, "template_found": tpl is not None,
            })
        except AppError as exc:
            results.append({"index": idx, "ok": False, "error": {"code": exc.code, "message": exc.message}})
    return {"results": results, "block_incomplete": app_settings.current().block_incomplete}


@router.patch("/{request_id}")
def edit_request(
    request_id: int, body: RequestPatch, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    req = _admin_request(db, request_id)
    if req.status not in OPEN_STATUSES:
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be edited.")
    changes = body.model_dump(exclude_unset=True)
    old = {k: getattr(req, k) for k in changes}
    if "employee_term_id" in changes and changes["employee_term_id"] is not None:
        term = db.get(EmployeeTerm, changes["employee_term_id"])
        if term is None or term.employee_id != req.employee_id:
            raise AppError(422, "INVALID_TERM", "The term does not belong to this employee.")
        req.employee_term_id = term.id
    if changes.get("letter_type"):
        if not db.execute(select(LetterTemplate.id).where(
            LetterTemplate.letter_type == changes["letter_type"], LetterTemplate.is_active.is_(True)).limit(1)).first():
            raise AppError(422, "INVALID_LETTER_TYPE", "That letter type is not available.")
        if changes["letter_type"] != req.letter_type:
            req.letter_type = changes["letter_type"]
            req.assigned_template_id = None  # the previous template no longer matches the type
    if "params" in changes:
        req.params = changes["params"]
    if "admin_notes" in changes:
        req.admin_notes = changes["admin_notes"]
    events.request_edited(db, req, admin, changes)
    audit.log(db, request, admin, "REQUEST_EDITED", "letter_request", req.id, old=old, new=changes)
    db.commit()
    db.refresh(req)
    return _out(req)


@router.get("")
def list_requests(
    q: str | None = None, status: RequestStatus | None = None, statuses: str | None = None, letter_type: str | None = None,
    employee_id: int | None = None, company_id: int | None = None,
    date_from: date | None = None, date_to: date | None = None,
    page: PageParams = Depends(), db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    stmt = scoped_requests(db, user).order_by(LetterRequest.id.desc())
    if q:
        stmt = stmt.where(or_(
            LetterRequest.request_number.ilike(f"%{q}%"),
            LetterRequest.employee_id.in_(select(Employee.id).where(Employee.full_name.ilike(f"%{q}%"))),
        ))
    if status:
        stmt = stmt.where(LetterRequest.status == status)
    if statuses:  # comma-separated, e.g. "APPROVED,REGENERATION_REQUESTED"
        try:
            wanted = [RequestStatus(x.strip()) for x in statuses.split(",") if x.strip()]
        except ValueError as exc:
            raise AppError(422, "VALIDATION_ERROR", "Unknown status in 'statuses'.") from exc
        stmt = stmt.where(LetterRequest.status.in_(wanted))
    if letter_type:
        stmt = stmt.where(LetterRequest.letter_type == letter_type)
    if employee_id:
        stmt = stmt.where(LetterRequest.employee_id == employee_id)
    if company_id:
        # Match the assigned company, or (before assignment) the company on the employee's term.
        stmt = stmt.where(or_(
            LetterRequest.assigned_company_id == company_id,
            LetterRequest.employee_term_id.in_(select(EmployeeTerm.id).where(EmployeeTerm.company_id == company_id)),
        ))
    if date_from:
        stmt = stmt.where(LetterRequest.requested_at >= datetime.combine(date_from, time.min))
    if date_to:
        stmt = stmt.where(LetterRequest.requested_at <= datetime.combine(date_to, time.max))
    return paginate(db, stmt, page, RequestOut)


@router.get("/{request_id}")
def get_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    return _out(get_request_or_404(db, user, request_id))


def _apply_assignment(db: Session, req: LetterRequest, body: AssignIn | None) -> tuple[Company, LetterTemplate, date]:
    if body is not None:
        company, template = db.get(Company, body.company_id), db.get(LetterTemplate, body.template_id)
        if company is None or template is None:
            raise AppError(422, "INVALID_ASSIGNMENT", "Unknown company or template.")
        documents.check_assignment(req, company, template)
        req.assigned_company_id, req.assigned_template_id = company.id, template.id
        # An employee term with no company yet takes the one the admin chose, so the employee record shows it too.
        # A term that already has a company is never changed here; a different choice stays on this request only.
        term = db.get(EmployeeTerm, req.employee_term_id)
        if term is not None and term.company_id is None:
            term.company_id = company.id
        if body.letter_date:
            req.letter_date = body.letter_date
        if body.params is not None:
            req.params = {**(req.params or {}), **body.params}
        if body.admin_notes is not None:
            req.admin_notes = body.admin_notes
    if req.assigned_company_id is None or req.assigned_template_id is None:
        # Nothing chosen explicitly: use the company on the employee's term and its newest active template.
        company, template = documents.resolve_assignment(db, req)
        req.assigned_company_id, req.assigned_template_id = company.id, template.id
    else:
        company = db.get(Company, req.assigned_company_id)
        template = db.get(LetterTemplate, req.assigned_template_id)
    assert company is not None and template is not None
    return company, template, req.letter_date or date.today()


def _admin_request(db: Session, request_id: int) -> LetterRequest:
    req = db.execute(select(LetterRequest).where(LetterRequest.id == request_id)).unique().scalar_one_or_none()
    if req is None:
        raise AppError(404, "NOT_FOUND", "Letter request not found.")
    return req


@router.put("/{request_id}/assign")
def assign(
    request_id: int, body: AssignIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    req = _admin_request(db, request_id)
    if req.status not in OPEN_STATUSES:
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be assigned.")
    _apply_assignment(db, req, body)
    if req.status in (RequestStatus.SUBMITTED, RequestStatus.PENDING_ADMIN):
        workflow.record(db, req, RequestStatus.ASSIGNED, admin, "Company and template assigned")
    audit.log(db, request, admin, "COMPANY_ASSIGNED", "letter_request", req.id,
              new={"company_id": req.assigned_company_id, "template_id": req.assigned_template_id})
    db.commit()
    return _out(req)


@router.post("/{request_id}/validate", response_model=ValidationOut)
def validate(
    request_id: int, body: AssignIn | None = None, db: Session = Depends(get_db), _: User = Depends(require_admin)
) -> ValidationOut:
    req = _admin_request(db, request_id)
    company, template, letter_date = _apply_assignment(db, req, body)
    res = documents.validate_assignment(req, company, template, letter_date, req.params)
    db.commit()
    return ValidationOut(valid=res.valid, missing_fields=res.missing_fields)


@router.get("/{request_id}/generation-plan")
def generation_plan(request_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    """Read-only readiness report for an approved request (which template will be used, what is missing)."""
    req = _admin_request(db, request_id)
    plan = documents.generation_plan(db, req)
    plan["status"] = req.status.value
    plan["approved"] = req.status in GENERATABLE
    return plan


def _generate_one(db: Session, http: Request, admin: User, req: LetterRequest, body: AssignIn | None = None) -> Letter:
    """Approval gate -> assignment -> validation -> PDF -> history/notification/audit. Caller commits."""
    _require_approved(req)
    company, template, letter_date = _apply_assignment(db, req, body)
    previous = db.execute(
        select(Letter).where(Letter.request_id == req.id, Letter.status == LetterStatus.AVAILABLE)
        .order_by(Letter.id.desc())
    ).unique().scalars().first()
    letter = documents.generate_letter(db, req, admin, company, template, letter_date, req.params, supersedes=previous)
    req.letter_date = letter_date
    workflow.record(db, req, RequestStatus.GENERATED, admin, f"Letter {letter.letter_number} generated")
    events.generated(db, req, admin, letter)
    audit.log(db, http, admin, "LETTER_GENERATED", "letter", letter.id,
              new={"letter_number": letter.letter_number, "request_id": req.id, "template_id": template.id,
                   "template_version": template.version, "letter_date": letter_date})
    return letter


@router.post("/{request_id}/generate", status_code=201)
def generate(
    request_id: int, request: Request, body: AssignIn | None = None, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    req = _admin_request(db, request_id)
    letter = _generate_one(db, request, admin, req, body)
    db.commit()
    db.refresh(letter)
    return LetterOut.model_validate(letter).model_dump(mode="json")


@router.post("/generate-batch")
def generate_batch(
    body: BatchGenerateIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    """Generate several approved requests in one go, using each one's own company and newest active template.

    Each request is handled independently (own savepoint). Payslips (need a month range) and hike letters (need a revised
    salary) are skipped with ``NEEDS_INPUT`` and must be generated from their own request page.
    """
    results: list[dict[str, Any]] = []
    done = 0
    for rid in dict.fromkeys(body.request_ids):
        try:
            with db.begin_nested():
                req = _admin_request(db, rid)
                if documents.is_payslip(req.letter_type):
                    raise AppError(422, "NEEDS_INPUT", "Payslips need a month range. Generate them from the request page.")
                if "hike" in req.letter_type.lower() and not (req.params or {}).get("revised_salary"):
                    raise AppError(422, "NEEDS_INPUT", "A hike letter needs a revised salary. Generate it from the request page.")
                letter = _generate_one(db, request, admin, req)
                number, label = letter.letter_number, req.request_number
            done += 1
            results.append({"request_id": rid, "request_number": label, "success": True, "letter_number": number})
        except AppError as exc:
            failure: dict[str, Any] = {"request_id": rid, "success": False, "error": {"code": exc.code, "message": exc.message}}
            if exc.code == "MISSING_REQUIRED_FIELDS" and isinstance(exc.details, list):
                failure["missing_fields"] = exc.details
            results.append(failure)
    audit.log(db, request, admin, "LETTER_BATCH_GENERATED", "letter_batch", None,
              new={"requested": len(results), "generated": done})
    db.commit()
    return {"total": len(results), "generated": done, "failed": len(results) - done, "results": results}


@router.post("/{request_id}/generate-payslips")
def generate_payslips(
    request_id: int, body: PayslipBatchGenerateIn, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    req = _admin_request(db, request_id)
    _require_approved(req)
    if "payslip" not in req.letter_type.lower().replace(" ", "").replace("-", ""):
        raise AppError(422, "INVALID_LETTER_TYPE", "Monthly generation is only available for payslip requests.")

    start = date.fromisoformat(f"{body.start_month}-01")
    end = date.fromisoformat(f"{body.end_month}-01")
    months = month_range(start, end)
    if not months:
        raise AppError(422, "INVALID_MONTH_RANGE", f"Select an ordered range of 1 to {MAX_PAYSLIP_MONTHS} months.")

    company, template, letter_date = _apply_assignment(db, req, body)
    monthly_params: list[dict[str, Any]] = []
    missing: set[str] = set()
    for month in months:
        params = {
            **(req.params or {}),
            "month_year": f"{calendar.month_abbr[month.month]}-{month.year}",
            "days_worked": str(month_working_days(month.year, month.month)),
            "total_days": str(month_calendar_days(month.year, month.month)),
        }
        monthly_params.append(params)
        result = documents.validate_assignment(req, company, template, letter_date, params)
        missing.update(result.missing_fields)
    if missing:
        raise AppError(422, "MISSING_REQUIRED_FIELDS", "Letter cannot be generated.", sorted(missing))

    batch_id = str(uuid.uuid4())
    req.assigned_company_id, req.assigned_template_id = company.id, template.id
    req.letter_date = letter_date
    generated: list[Letter] = []
    for params in monthly_params:
        req.params = params
        letter = documents.generate_letter(db, req, admin, company, template, letter_date, params)
        generated.append(letter)
        audit.log(
            db, request, admin, "LETTER_GENERATED", "letter", letter.id,
            new={
                "letter_number": letter.letter_number,
                "request_id": req.id,
                "template_id": template.id,
                "template_version": template.version,
                "letter_date": letter_date,
                "payslip_month": params["month_year"],
                "days_worked": params["days_worked"],
                "total_days": params["total_days"],
            },
        )

    workflow.record(db, req, RequestStatus.GENERATED, admin, f"{len(generated)} payslips generated")
    events.payslips_generated(db, req, admin, len(generated))
    audit.log(
        db, request, admin, "PAYSLIP_BATCH_GENERATED", "letter_batch", batch_id,
        new={"request_id": req.id, "total": len(generated), "start_month": body.start_month, "end_month": body.end_month},
    )
    db.commit()

    for letter in generated:
        db.refresh(letter)
    return {
        "batch_id": batch_id,
        "total": len(generated),
        "letters": [LetterOut.model_validate(letter).model_dump(mode="json") for letter in generated],
    }


@router.post("/{request_id}/start-review")
def start_review(
    request_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    req = _admin_request(db, request_id)
    if req.status not in (RequestStatus.SUBMITTED, RequestStatus.PENDING_ADMIN, RequestStatus.ASSIGNED, RequestStatus.VALIDATING):
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be moved to review.")
    workflow.record(db, req, RequestStatus.UNDER_REVIEW, admin, "Review started")
    events.review_started(db, req, admin)
    audit.log(db, request, admin, "REQUEST_REVIEW_STARTED", "letter_request", req.id)
    db.commit()
    return _out(req)


@router.post("/{request_id}/approve")
def approve(
    request_id: int, request: Request, body: ApproveIn | None = None, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    req = _admin_request(db, request_id)
    if req.status not in workflow.PRE_APPROVAL:
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be approved.")
    note = body.note if body else None
    if note:
        req.admin_notes = note
    workflow.record(db, req, RequestStatus.APPROVED, admin, note or "Approved")
    events.approved(db, req, admin)
    audit.log(db, request, admin, "REQUEST_APPROVED", "letter_request", req.id, new={"note": note})
    db.commit()
    return _out(req)


@router.get("/{request_id}/history")
def history(request_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    req = get_request_or_404(db, user, request_id)  # ownership enforced
    rows = db.execute(
        select(RequestStatusHistory).where(RequestStatusHistory.request_id == req.id).order_by(RequestStatusHistory.id)
    ).unique().scalars()
    return [HistoryOut.model_validate(r).model_dump(mode="json") for r in rows]


@router.post("/{request_id}/reject")
def reject(
    request_id: int, body: RejectIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    req = _admin_request(db, request_id)
    if req.status not in OPEN_STATUSES:
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be rejected.")
    req.admin_notes = body.admin_notes
    workflow.record(db, req, RequestStatus.REJECTED, admin, body.admin_notes)
    events.rejected(db, req, admin, body.admin_notes)
    audit.log(db, request, admin, "REQUEST_REJECTED", "letter_request", req.id, new={"admin_notes": body.admin_notes})
    db.commit()
    return _out(req)


@router.post("/{request_id}/cancel")
def cancel(request_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    req = get_request_or_404(db, user, request_id)
    cancellable = OPEN_STATUSES if user.role == Role.ADMIN else workflow.PRE_APPROVAL
    if req.status not in cancellable:
        raise AppError(409, "INVALID_STATE", f"A request in status {req.status.value} cannot be cancelled.")
    workflow.record(db, req, RequestStatus.CANCELLED, user, "Cancelled")
    events.cancelled(db, req, user)
    audit.log(db, request, user, "REQUEST_CANCELLED", "letter_request", req.id)
    db.commit()
    return _out(req)


@router.post("/{request_id}/request-regeneration")
def request_regeneration(
    request_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    req = get_request_or_404(db, user, request_id)
    if req.status != RequestStatus.GENERATED:
        raise AppError(409, "INVALID_STATE", "Only generated requests can be sent for regeneration.")
    workflow.record(db, req, RequestStatus.REGENERATION_REQUESTED, user, "Regeneration requested")
    events.regeneration_requested(db, req, user)
    audit.log(db, request, user, "REGENERATION_REQUESTED", "letter_request", req.id)
    db.commit()
    return _out(req)
