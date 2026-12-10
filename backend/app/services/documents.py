"""DocumentGenerationService: validate, render DOCX, convert to PDF, persist letter record."""
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.document_engine import context as ctxmod
from app.document_engine.pdf import PdfConversionError, convert_docx_to_pdf, validate_pdf_data
from app.document_engine.replacer import find_placeholders, render_docx
from app.models import Company, Employee, EmployeeTerm, Letter, LetterRequest, LetterStatus, LetterTemplate, User
from app.services import employee_ids, health, storage
from app.services.numbering import next_number


@dataclass
class ValidationResult:
    valid: bool
    missing_fields: list[str]


PAYSLIP_AUTO_FIELDS = {"month_year", "days_worked", "total_days"}  # filled from the month range at generation


def convert_timed(db: Session, docx: Path, pdf: Path, kind: str) -> None:
    """Convert DOCX to PDF and record the outcome and duration for the health dashboard (even when it fails)."""
    started = time.perf_counter()
    try:
        convert_docx_to_pdf(docx, pdf)  # looked up at call time, so tests can replace it
    except Exception as exc:
        health.queue_pdf_job(db, kind, False, round((time.perf_counter() - started) * 1000), str(exc))
        raise
    health.queue_pdf_job(db, kind, True, round((time.perf_counter() - started) * 1000), None)


def is_payslip(letter_type: str) -> bool:
    return "payslip" in letter_type.lower().replace(" ", "").replace("-", "")


def _active_templates(db: Session, company_id: int, letter_type: str) -> list[LetterTemplate]:
    return list(db.execute(
        select(LetterTemplate).where(
            LetterTemplate.company_id == company_id, LetterTemplate.letter_type == letter_type, LetterTemplate.is_active.is_(True)
        ).order_by(LetterTemplate.version.desc(), LetterTemplate.id.desc())
    ).scalars())


def _pick_template(req: LetterRequest, templates: list[LetterTemplate]) -> LetterTemplate | None:
    """Admin's explicit choice wins, then the requester's, then the newest active version."""
    for wanted in (req.assigned_template_id, req.requested_template_id):
        for t in templates:
            if wanted is not None and t.id == wanted:
                return t
    return templates[0] if templates else None


def resolve_assignment(db: Session, req: LetterRequest) -> tuple[Company, LetterTemplate]:
    """Pick the company (assigned, else the one on the employee's term) and its newest active template of the type."""
    company = db.get(Company, req.assigned_company_id) if req.assigned_company_id else req.employee_term.company
    if company is None:
        raise AppError(422, "COMPANY_REQUIRED", "No company is set on this employee's term. Assign one (or choose it here) first.")
    template = _pick_template(req, _active_templates(db, company.id, req.letter_type))
    if template is None:
        raise AppError(422, "TEMPLATE_NOT_FOUND", f"No active '{req.letter_type}' template exists for {company.name}.")
    return company, template


def generation_plan(db: Session, req: LetterRequest) -> dict[str, Any]:
    """Everything the admin needs before generating: which company/template will be used and what is still missing."""
    emp, term = req.employee, req.employee_term
    company = db.get(Company, req.assigned_company_id) if req.assigned_company_id else term.company
    templates = _active_templates(db, company.id, req.letter_type) if company is not None else []
    chosen = _pick_template(req, templates)
    payslip = is_payslip(req.letter_type)
    hike = "hike" in req.letter_type.lower()
    params = req.params or {}

    employee_missing: list[str] = []
    term_missing: list[str] = []
    request_missing: list[str] = []
    if chosen is not None and company is not None:
        path = storage.safe_path(chosen.file_path)
        ctx = ctxmod.build_context(emp, term, company, date.today(), "PREVIEW", params)
        for f in ctxmod.validate_fields(ctx, chosen.required_fields or [], find_placeholders(path) if path.exists() else []):
            if f in ctxmod.ALLOWED_PARAMS:
                if not (payslip and f in PAYSLIP_AUTO_FIELDS):
                    request_missing.append(f)
            elif f == "employee_code":
                continue  # assigned automatically when the document is generated (services/employee_ids.py)
            elif ctxmod.field_category(f) in ("employee", "admin"):
                employee_missing.append(f)
            else:
                term_missing.append(f)  # term fields and custom fields stored with the term
    if hike and not params.get("revised_salary") and "revised_salary" not in request_missing:
        request_missing.append("revised_salary")

    if company is None:
        company_msg = "No company is set on this employee's term."
    elif not company.is_active:
        company_msg = f"{company.name} is inactive."
    elif chosen is None:
        company_msg = f"No active '{req.letter_type}' template exists for {company.name}."
    else:
        company_msg = None
    checks = [
        {"key": "employee", "label": "Employee details", "ok": not employee_missing, "missing": sorted(employee_missing)},
        {"key": "term", "label": f"Employment term {term.term_number}", "ok": not term_missing, "missing": sorted(term_missing)},
        {"key": "template", "label": "Company & template", "ok": company_msg is None, "missing": [], "message": company_msg},
        {"key": "request", "label": "Request details", "ok": not request_missing, "missing": sorted(request_missing)},
    ]
    return {
        "company": {"id": company.id, "name": company.name} if company else None,
        "template": {"id": chosen.id, "name": chosen.name, "version": chosen.version} if chosen else None,
        "alternatives": [{"id": t.id, "name": t.name, "version": t.version} for t in templates],
        "letter_date": (req.letter_date or date.today()).isoformat(),
        "is_payslip": payslip, "is_hike": hike, "checks": checks,
        "ready": all(c["ok"] for c in checks),
    }


def input_gaps(
    db: Session, emp: Employee, term: EmployeeTerm, letter_type: str,
    templates: dict[tuple[int, str], LetterTemplate | None], placeholders: dict[int, list[str]],
) -> tuple[Company | None, LetterTemplate | None, list[dict[str, str]]]:
    """What is still missing for this document, judged against the term's company and that company's newest active template.

    Nothing can be judged until a company is assigned. Values an admin supplies per request (payslip month, revised salary...)
    are not reported. ``templates`` / ``placeholders`` are caches shared across a batch."""
    company = term.company
    tpl: LetterTemplate | None = None
    if company is not None and company.is_active:
        key = (company.id, letter_type)
        if key not in templates:
            templates[key] = db.execute(
                select(LetterTemplate).where(
                    LetterTemplate.company_id == company.id, LetterTemplate.letter_type == letter_type, LetterTemplate.is_active.is_(True)
                ).order_by(LetterTemplate.version.desc()).limit(1)
            ).scalars().first()
        tpl = templates[key]
    missing: list[dict[str, str]] = []
    if tpl is not None and company is not None:
        if tpl.id not in placeholders:
            path = storage.safe_path(tpl.file_path)
            placeholders[tpl.id] = find_placeholders(path) if path.exists() else []
        ctx = ctxmod.build_context(emp, term, company, date.today(), "PREVIEW", None)
        fields = ctxmod.validate_fields(ctx, tpl.required_fields or [], placeholders[tpl.id])
        missing = [{"field": f, "category": ctxmod.field_category(f)} for f in fields if f not in ctxmod.ALLOWED_PARAMS]
    return company, tpl, missing


def check_assignment(req: LetterRequest, company: Company, template: LetterTemplate) -> None:
    if not company.is_active:
        raise AppError(422, "COMPANY_INACTIVE", "The selected company is not active.")
    if not template.is_active:
        raise AppError(422, "TEMPLATE_INACTIVE", "The selected template is not active.")
    if template.company_id != company.id:
        raise AppError(422, "TEMPLATE_COMPANY_MISMATCH", "The template does not belong to the selected company.")
    if template.letter_type != req.letter_type:
        raise AppError(422, "TEMPLATE_TYPE_MISMATCH", "The template's letter type does not match the request.")


def validate_assignment(
    req: LetterRequest, company: Company, template: LetterTemplate, letter_date: date | None,
    params: dict[str, Any] | None,
) -> ValidationResult:
    check_assignment(req, company, template)
    tpl_path = storage.safe_path(template.file_path)
    if not tpl_path.exists():
        raise AppError(500, "TEMPLATE_FILE_MISSING", "The template file is missing on the server.")
    ctx = ctxmod.build_context(req.employee, req.employee_term, company, letter_date, "PREVIEW", params)
    missing = ctxmod.validate_fields(ctx, template.required_fields or [], find_placeholders(tpl_path))
    if "hike" in req.letter_type.lower() and not (params or {}).get("revised_salary"):
        missing = sorted({*missing, "revised_salary"})
    return ValidationResult(valid=not missing, missing_fields=missing)


def render_preview_pdf(
    db: Session, template: LetterTemplate, employee: Employee | None = None, term: EmployeeTerm | None = None,
) -> tuple[bytes, list[str]]:
    """Render a template to PDF for previewing. Nothing is stored and no letter number is consumed.

    Uses sample data unless a real employee + term are given. Placeholders that cannot be resolved are shown as
    ``[field_name]`` and returned so the admin can see what the template still needs.
    """
    tpl_path = storage.safe_path(template.file_path)
    if not tpl_path.exists():
        raise AppError(500, "TEMPLATE_FILE_MISSING", "The template file is missing on the server.")
    sample_emp, sample_term, sample_params = ctxmod.sample_records()
    ctx = ctxmod.build_context(employee or sample_emp, term or sample_term, template.company, date.today(), "PREVIEW", sample_params)
    base = ctxmod.make_resolver(ctx)
    missing: set[str] = set()

    def resolver(raw: str) -> str | None:
        value = base(raw)
        if value is None:
            missing.add(ctxmod.canonical(raw))
            return f"[{ctxmod.canonical(raw)}]"
        return value

    try:
        with TemporaryDirectory(prefix="hrms-preview-") as temporary_dir:
            docx_abs = Path(temporary_dir) / "preview.docx"
            pdf_abs = Path(temporary_dir) / "preview.pdf"
            render_docx(tpl_path, docx_abs, resolver)
            convert_timed(db, docx_abs, pdf_abs, "preview")
            data = pdf_abs.read_bytes()
            validate_pdf_data(data)
    except PdfConversionError as exc:
        raise AppError(502, "PDF_CONVERSION_FAILED", str(exc)) from exc
    return data, sorted(missing)


def generate_letter(
    db: Session, req: LetterRequest, admin: User, company: Company, template: LetterTemplate,
    letter_date: date, params: dict[str, Any] | None, supersedes: Letter | None = None,
) -> Letter:
    employee_ids.ensure(db, req.employee, req.employee_term, company)  # consultancies and users never enter one
    result = validate_assignment(req, company, template, letter_date, params)
    if not result.valid:
        raise AppError(422, "MISSING_REQUIRED_FIELDS", "Letter cannot be generated.", result.missing_fields)

    number = next_number(db, "LTR", letter_date)
    ctx = ctxmod.build_context(req.employee, req.employee_term, company, letter_date, number, params)
    try:
        with TemporaryDirectory(prefix="hrms-letter-") as temporary_dir:
            docx_abs = Path(temporary_dir) / "rendered.docx"
            pdf_abs = Path(temporary_dir) / "rendered.pdf"
            unresolved = render_docx(storage.safe_path(template.file_path), docx_abs, ctxmod.make_resolver(ctx))
            if unresolved:  # defensive: validation should have caught these
                raise AppError(422, "MISSING_REQUIRED_FIELDS", "Letter cannot be generated.", sorted(unresolved))
            convert_timed(db, docx_abs, pdf_abs, "letter")
            pdf_data = pdf_abs.read_bytes()
            validate_pdf_data(pdf_data)
    except PdfConversionError as exc:
        raise AppError(502, "PDF_CONVERSION_FAILED", str(exc)) from exc

    letter = Letter(
        letter_number=number, request_id=req.id, employee_id=req.employee_id, employee_term_id=req.employee_term_id,
        company_id=company.id, template_id=template.id, template_version=template.version,
        letter_type=req.letter_type, letter_date=letter_date, pdf_data=pdf_data, file_path=None,
        generated_by=admin.id, status=LetterStatus.AVAILABLE,
        supersedes_letter_id=supersedes.id if supersedes else None,
    )
    db.add(letter)
    if supersedes:
        supersedes.status = LetterStatus.SUPERSEDED  # kept as a historical record, never deleted
    db.flush()
    return letter
