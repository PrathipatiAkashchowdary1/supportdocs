from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload, load_only

from app.core.errors import AppError
from app.database.session import get_db
from app.document_engine.pdf import PdfConversionError, validate_pdf_data
from app.models import Company, Employee, Letter, LetterRequest, LetterStatus, LetterTemplate, RequestStatus, Role, User
from app.routers.deps import current_user, require_admin
from app.schemas.schemas import LetterOut, RegenerateIn
from app.services import audit, documents, events, storage, workflow
from app.services.access import get_letter_or_404, scoped_letters
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/letters", tags=["letters"])


@router.get("")
def list_letters(
    q: str | None = None, employee_id: int | None = None, request_id: int | None = None, company_id: int | None = None,
    template_id: int | None = None, letter_type: str | None = None, status: LetterStatus | None = None,
    date_from: date | None = None, date_to: date | None = None,
    page: PageParams = Depends(), db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    stmt = scoped_letters(db, user).order_by(Letter.id.desc())
    if q:
        stmt = stmt.where(or_(
            Letter.letter_number.ilike(f"%{q}%"),
            Letter.employee_id.in_(select(Employee.id).where(Employee.full_name.ilike(f"%{q}%"))),
        ))
    if employee_id:
        stmt = stmt.where(Letter.employee_id == employee_id)
    if request_id:
        stmt = stmt.where(Letter.request_id == request_id)
    if company_id:
        stmt = stmt.where(Letter.company_id == company_id)
    if template_id:
        stmt = stmt.where(Letter.template_id == template_id)
    if letter_type:
        stmt = stmt.where(Letter.letter_type == letter_type)
    if status and user.role == Role.ADMIN:
        stmt = stmt.where(Letter.status == status)
    if date_from:
        stmt = stmt.where(Letter.letter_date >= date_from)
    if date_to:
        stmt = stmt.where(Letter.letter_date <= date_to)
    total = db.execute(
        select(func.count()).select_from(
            stmt.with_only_columns(Letter.id, maintain_column_froms=True).order_by(None).subquery()
        )
    ).scalar_one()
    list_stmt = stmt.options(
        load_only(
            Letter.id, Letter.letter_number, Letter.request_id, Letter.employee_id, Letter.employee_term_id,
            Letter.company_id, Letter.template_id, Letter.template_version, Letter.letter_type, Letter.letter_date,
            Letter.generated_at, Letter.status, Letter.supersedes_letter_id,
        ),
        joinedload(Letter.employee).load_only(Employee.id, Employee.full_name),
        joinedload(Letter.company).load_only(Company.id, Company.name),
        joinedload(Letter.template).load_only(LetterTemplate.id, LetterTemplate.name),
    )
    return paginate(db, list_stmt, page, LetterOut, total=total)


def _version_chain(db: Session, letter: Letter) -> list[Letter]:
    """The letter's regeneration history for its request, oldest first (follows ``supersedes_letter_id`` both ways).

    Other letters of the same request that are *not* versions of this one (e.g. the other months of a payslip batch) are not included."""
    same = {x.id: x for x in db.execute(select(Letter).where(Letter.request_id == letter.request_id)).unique().scalars()}
    chain = [letter]
    cur = letter
    while cur.supersedes_letter_id in same:
        cur = same[cur.supersedes_letter_id]
        chain.insert(0, cur)
    newer = {x.supersedes_letter_id: x for x in same.values() if x.supersedes_letter_id is not None}
    cur = letter
    while cur.id in newer:
        cur = newer[cur.id]
        chain.append(cur)
    return chain


def _size_bytes(db: Session, letter: Letter) -> int | None:
    n = db.scalar(select(func.length(Letter.pdf_data)).where(Letter.id == letter.id))
    if n is None and letter.file_path:
        path = storage.safe_path(letter.file_path)
        return path.stat().st_size if path.exists() else None
    return int(n) if n is not None else None


@router.get("/{letter_id}")
def get_letter(letter_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """One document with what the preview workspace needs.

    Visibility follows the same rules as the list: non-admins only ever get their own AVAILABLE letters, never other
    versions, the generating admin's name, or anything about letters they cannot see."""
    letter = get_letter_or_404(db, user, letter_id)
    req = db.execute(select(LetterRequest).where(LetterRequest.id == letter.request_id)).unique().scalar_one()
    chain = _version_chain(db, letter)
    is_admin = user.role == Role.ADMIN
    related = db.execute(
        scoped_letters(db, user).where(Letter.request_id == letter.request_id, Letter.id.notin_([x.id for x in chain])).order_by(Letter.id)
    ).unique().scalars()
    generator = db.get(User, letter.generated_by) if is_admin else None
    return LetterOut.model_validate(letter).model_dump(mode="json") | {
        "request_number": req.request_number,
        "request_status": req.status.value,
        "term_number": req.term_number,
        "version_number": chain.index(letter) + 1,
        "version_count": len(chain),
        "size_bytes": _size_bytes(db, letter),
        "generated_by": generator.username if generator else None,
        "versions": [
            {"id": x.id, "letter_number": x.letter_number, "status": x.status.value, "generated_at": x.generated_at.isoformat(),
             "template_version": x.template_version, "current": x.id == letter.id}
            for x in chain
        ] if is_admin else [],
        "related": [
            {"id": x.id, "letter_number": x.letter_number, "letter_date": x.letter_date.isoformat(), "status": x.status.value}
            for x in related
        ],
    }


@router.get("/{letter_id}/download")
def download(
    letter_id: int, request: Request, inline: bool = False, format: str = "pdf",
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    # Visibility (ownership + AVAILABLE) is enforced in the query; the file path never leaves the server.
    letter = get_letter_or_404(db, user, letter_id)
    if format != "pdf":
        raise AppError(422, "VALIDATION_ERROR", "Only PDF downloads are available.")
    if letter.pdf_data is not None:
        try:
            validate_pdf_data(letter.pdf_data)
        except PdfConversionError as exc:
            raise AppError(
                500, "PDF_CORRUPT", "The stored PDF is incomplete. An administrator must regenerate this letter."
            ) from exc
        audit.log(db, request, user, "LETTER_VIEWED" if inline else "LETTER_DOWNLOADED", "letter", letter.id, new={"format": "pdf"})
        db.commit()
        disposition = "inline" if inline else "attachment"
        return Response(
            content=letter.pdf_data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'{disposition}; filename="{letter.letter_number}.pdf"'},
        )

    path = storage.safe_path(letter.file_path) if letter.file_path else None
    if path is None or not path.exists():
        raise AppError(404, "FILE_NOT_FOUND", "The letter file is not available.")
    audit.log(db, request, user, "LETTER_VIEWED" if inline else "LETTER_DOWNLOADED", "letter", letter.id, new={"format": "pdf"})
    db.commit()
    return FileResponse(
        path, media_type="application/pdf", filename=f"{letter.letter_number}.pdf",
        content_disposition_type="inline" if inline else "attachment",
    )


@router.post("/{letter_id}/revoke")
def revoke_letter(
    letter_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    letter = db.execute(select(Letter).where(Letter.id == letter_id)).unique().scalar_one_or_none()
    if letter is None:
        raise AppError(404, "NOT_FOUND", "Letter not found.")
    if letter.status != LetterStatus.AVAILABLE:
        raise AppError(409, "INVALID_STATE", "Only an available letter can be revoked.")

    letter.status = LetterStatus.REVOKED
    events.letter_revoked(db, db.get(LetterRequest, letter.request_id), admin, letter)
    audit.log(
        db, request, admin, "LETTER_REVOKED", "letter", letter.id,
        old={"status": LetterStatus.AVAILABLE.value},
        new={"status": LetterStatus.REVOKED.value, "letter_number": letter.letter_number},
    )
    db.commit()
    db.refresh(letter)
    return LetterOut.model_validate(letter).model_dump(mode="json")


@router.delete("/{letter_id}", status_code=204)
def delete_letter(
    letter_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> None:
    letter = db.execute(select(Letter).where(Letter.id == letter_id)).unique().scalar_one_or_none()
    if letter is None:
        raise AppError(404, "NOT_FOUND", "Letter not found.")

    # Preserve newer letters even if their predecessor is permanently deleted.
    db.execute(update(Letter).where(Letter.supersedes_letter_id == letter.id).values(supersedes_letter_id=None))
    audit.log(
        db, request, admin, "LETTER_DELETED", "letter", letter.id,
        old={
            "letter_number": letter.letter_number,
            "status": letter.status.value,
            "employee_id": letter.employee_id,
        },
    )
    legacy_file_path = letter.file_path
    db.delete(letter)
    db.commit()

    if legacy_file_path:
        legacy_path = storage.safe_path(legacy_file_path)
        legacy_path.unlink(missing_ok=True)


@router.post("/{letter_id}/regenerate", status_code=201)
def regenerate(
    letter_id: int, body: RegenerateIn, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    old = get_letter_or_404(db, admin, letter_id)
    if old.status != LetterStatus.AVAILABLE:
        raise AppError(409, "INVALID_STATE", "Only the current (available) letter can be regenerated.")
    req = db.execute(select(LetterRequest).where(LetterRequest.id == old.request_id)).unique().scalar_one()
    company = db.get(Company, old.company_id)
    template = db.get(LetterTemplate, body.template_id) if body.template_id else db.get(LetterTemplate, old.template_id)
    if company is None or template is None:
        raise AppError(422, "INVALID_ASSIGNMENT", "Unknown template.")
    new = documents.generate_letter(
        db, req, admin, company, template, body.letter_date or old.letter_date, req.params, supersedes=old
    )
    workflow.record(db, req, RequestStatus.GENERATED, admin, f"Letter {new.letter_number} regenerated")
    events.regenerated(db, req, admin, new)
    req.assigned_template_id, req.letter_date = template.id, new.letter_date
    if body.admin_notes:
        req.admin_notes = body.admin_notes
    audit.log(db, request, admin, "LETTER_REGENERATED", "letter", new.id,
              old={"letter_number": old.letter_number}, new={"letter_number": new.letter_number})
    db.commit()
    db.refresh(new)
    return LetterOut.model_validate(new).model_dump(mode="json")
