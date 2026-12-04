import json

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.document_engine.context import SYSTEM_FIELDS, canonical, standard_fields
from app.document_engine.replacer import find_placeholders
from app.models import Company, EmployeeTerm, LetterTemplate, User
from app.routers.deps import current_user, require_admin
from app.schemas.schemas import PlaceholderOut, PreviewIn, TemplateDetailOut, TemplateOut, TemplatePatch
from app.services import audit, documents, storage
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api", tags=["templates"])


@router.get("/letter-types")
def letter_types(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[str]:
    """Letter types that currently have at least one active template (no hard-coded list)."""
    rows = db.execute(
        select(LetterTemplate.letter_type).where(LetterTemplate.is_active.is_(True)).distinct().order_by(LetterTemplate.letter_type)
    )
    return [r[0] for r in rows]


@router.get("/document-types")
def document_types(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[dict]:
    """Requestable document types with a description and the companies that have an active template.

    Company ids only (no names or files), so requesters can tell which of their employment terms a document applies to.
    """
    rows = db.execute(
        select(LetterTemplate.letter_type, LetterTemplate.company_id, LetterTemplate.description, LetterTemplate.version)
        .where(LetterTemplate.is_active.is_(True)).order_by(LetterTemplate.letter_type, LetterTemplate.version.desc())
    ).all()
    out: dict[str, dict] = {}
    for letter_type, company_id, description, _version in rows:
        d = out.setdefault(letter_type, {"letter_type": letter_type, "description": None, "template_count": 0, "company_ids": []})
        d["template_count"] += 1
        if company_id not in d["company_ids"]:
            d["company_ids"].append(company_id)
        if not d["description"] and description:
            d["description"] = description
    return list(out.values())


@router.get("/templates")
def list_templates(
    q: str | None = None, company_id: int | None = None, letter_type: str | None = None,
    is_active: bool | None = None, page: PageParams = Depends(),
    db: Session = Depends(get_db), _: User = Depends(require_admin),
) -> dict:
    stmt = select(LetterTemplate).order_by(LetterTemplate.company_id, LetterTemplate.letter_type, LetterTemplate.version.desc())
    if q:
        stmt = stmt.where(or_(LetterTemplate.name.ilike(f"%{q}%"), LetterTemplate.letter_type.ilike(f"%{q}%")))
    if company_id is not None:
        stmt = stmt.where(LetterTemplate.company_id == company_id)
    if letter_type:
        stmt = stmt.where(LetterTemplate.letter_type == letter_type)
    if is_active is not None:
        stmt = stmt.where(LetterTemplate.is_active == is_active)
    return paginate(db, stmt, page, TemplateOut)


def _template_or_404(db: Session, template_id: int) -> LetterTemplate:
    tpl = db.get(LetterTemplate, template_id)
    if tpl is None:
        raise AppError(404, "NOT_FOUND", "Template not found.")
    return tpl


@router.get("/templates/{template_id}")
def get_template(template_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    """Template plus the placeholders found in its DOCX, flagged standard / custom."""
    tpl = _template_or_404(db, template_id)
    path = storage.safe_path(tpl.file_path)
    raw = find_placeholders(path) if path.exists() else []
    known = standard_fields(tpl.company)
    seen: set[str] = set()
    items: list[PlaceholderOut] = []
    for name in raw:
        field = canonical(name)
        if field in seen:
            continue
        seen.add(field)
        items.append(PlaceholderOut(name=name, field=field, standard=field in known))
    out = TemplateDetailOut.model_validate({**TemplateOut.model_validate(tpl).model_dump(), "placeholders": items})
    return out.model_dump(mode="json")


@router.post("/templates/{template_id}/preview")
def preview_template(
    template_id: int, request: Request, body: PreviewIn | None = None, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    """Render the template to a PDF (sample data, or a real employee term) without storing anything."""
    tpl = _template_or_404(db, template_id)
    employee = term = None
    if body and body.employee_term_id is not None:
        term = db.get(EmployeeTerm, body.employee_term_id)
        if term is None:
            raise AppError(404, "NOT_FOUND", "Employment term not found.")
        employee = term.employee
        audit.log(db, request, admin, "TEMPLATE_PREVIEWED_WITH_EMPLOYEE", "letter_template", tpl.id,
                  new={"employee_id": employee.id, "term_id": term.id})
        db.commit()
    pdf, missing = documents.render_preview_pdf(db, tpl, employee, term)
    return Response(
        content=pdf, media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="preview.pdf"',
            "X-Preview-Unresolved": ",".join(missing),
            "Cache-Control": "no-store",
        },
    )


@router.post("/templates", status_code=201)
async def upload_template(
    request: Request,
    name: str = Form(..., min_length=1, max_length=200),
    letter_type: str = Form(..., min_length=1, max_length=100),
    company_id: int = Form(...),
    description: str | None = Form(None),
    required_fields: str | None = Form(None, description="JSON array; defaults to the placeholders found in the file"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    company = db.get(Company, company_id)
    if company is None:
        raise AppError(422, "INVALID_COMPANY", "Unknown company.")
    data = await file.read(storage.get_settings().max_upload_size + 1)
    storage.validate_docx_upload(file.filename, data)
    rel = storage.save_template(data)
    detected = find_placeholders(storage.safe_path(rel))
    if required_fields:
        try:
            fields = json.loads(required_fields)
            assert isinstance(fields, list) and all(isinstance(f, str) for f in fields)
        except Exception as exc:
            storage.safe_path(rel).unlink(missing_ok=True)
            raise AppError(422, "INVALID_REQUIRED_FIELDS", "required_fields must be a JSON array of strings.") from exc
    else:
        fields = []
    fields = sorted({canonical(f) for f in [*fields, *detected]} - SYSTEM_FIELDS)
    latest = db.execute(
        select(func.max(LetterTemplate.version)).where(
            LetterTemplate.company_id == company_id, LetterTemplate.letter_type == letter_type,
            LetterTemplate.name == name,
        )
    ).scalar()
    tpl = LetterTemplate(
        name=name, letter_type=letter_type, company_id=company_id, file_path=rel, version=(latest or 0) + 1,
        description=description, required_fields=fields, is_active=True,
    )
    db.add(tpl)
    db.flush()
    audit.log(db, request, admin, "TEMPLATE_UPLOADED", "letter_template", tpl.id,
              new={"name": name, "letter_type": letter_type, "company_id": company_id, "version": tpl.version})
    db.commit()
    db.refresh(tpl)
    return TemplateOut.model_validate(tpl).model_dump(mode="json")


@router.patch("/templates/{template_id}")
def patch_template(
    template_id: int, body: TemplatePatch, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    tpl = db.get(LetterTemplate, template_id)
    if tpl is None:
        raise AppError(404, "NOT_FOUND", "Template not found.")
    changes = body.model_dump(exclude_unset=True)
    if "required_fields" in changes and changes["required_fields"] is not None:
        changes["required_fields"] = sorted({canonical(f) for f in changes["required_fields"]} - SYSTEM_FIELDS)
    if {"name", "letter_type", "company_id"} & set(changes):
        new_company = changes.get("company_id") or tpl.company_id
        if db.get(Company, new_company) is None:
            raise AppError(422, "INVALID_COMPANY", "Unknown company.")
        clash = db.execute(select(LetterTemplate.id).where(
            LetterTemplate.company_id == new_company,
            LetterTemplate.letter_type == (changes.get("letter_type") or tpl.letter_type),
            LetterTemplate.name == (changes.get("name") or tpl.name),
            LetterTemplate.version == tpl.version, LetterTemplate.id != tpl.id,
        )).first()
        if clash:
            raise AppError(409, "TEMPLATE_EXISTS", "A template with that company, type, name and version already exists.")
    old = {k: getattr(tpl, k) for k in changes}
    for k, v in changes.items():
        if v is not None:
            setattr(tpl, k, v)
    audit.log(db, request, admin, "TEMPLATE_UPDATED", "letter_template", tpl.id, old=old, new=changes)
    db.commit()
    return TemplateOut.model_validate(tpl).model_dump(mode="json")
