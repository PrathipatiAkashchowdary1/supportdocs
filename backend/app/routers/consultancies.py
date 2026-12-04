from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Consultancy, Employee, LetterRequest, Role, User
from app.routers.deps import require_admin, require_roles
from app.routers.users import create_user_account
from app.schemas.schemas import ConsultancyCreate, ConsultancyOut, ConsultancyPatch
from app.services import audit, events, workflow
from app.services.access import scoped_letters
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/consultancies", tags=["consultancies"])


@router.get("")
def list_consultancies(
    q: str | None = None, is_active: bool | None = None, page: PageParams = Depends(),
    db: Session = Depends(get_db), _: User = Depends(require_admin),
) -> dict:
    stmt = select(Consultancy).order_by(Consultancy.id.desc())
    if q:
        stmt = stmt.where(or_(Consultancy.name.ilike(f"%{q}%"), Consultancy.code.ilike(f"%{q}%")))
    if is_active is not None:
        stmt = stmt.where(Consultancy.is_active == is_active)
    return paginate(db, stmt, page, ConsultancyOut)


@router.post("", status_code=201)
def create_consultancy(
    body: ConsultancyCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    code = body.code.upper()
    if db.execute(select(Consultancy.id).where(Consultancy.code == code)).first():
        raise AppError(409, "CODE_TAKEN", "That consultancy code is already in use.")
    user, temp = create_user_account(db, body.username, Role.CONSULTANCY, body.password)
    c = Consultancy(
        name=body.name, code=code, user_id=user.id, contact_name=body.contact_name,
        contact_phone=body.contact_phone, contact_email=body.contact_email, address=body.address,
    )
    db.add(c)
    db.flush()
    audit.log(db, request, admin, "CONSULTANCY_CREATED", "consultancy", c.id,
              new={"name": c.name, "code": c.code, "username": user.username})
    db.commit()
    db.refresh(c)
    return {"consultancy": ConsultancyOut.model_validate(c).model_dump(mode="json"),
            "credentials": {"username": user.username, "temporary_password": temp}}


# ---- the signed-in consultancy's own profile ----
# The consultancy maintains its contact details. Name, code, login and active status are administrator-controlled
# (like Employee ID), so changing them here is refused; re-sending an unchanged value is allowed so forms keep working.
LOCKED_PROFILE_FIELDS = {"name", "is_active"}
require_consultancy = require_roles(Role.CONSULTANCY)


def _own_consultancy(db: Session, user: User) -> Consultancy:
    c = db.execute(select(Consultancy).where(Consultancy.user_id == user.id)).scalar_one_or_none()
    if c is None:
        raise AppError(403, "FORBIDDEN", "Consultancy account is not configured.")
    return c


def _profile(db: Session, c: Consultancy, user: User) -> dict:
    return ConsultancyOut.model_validate(c).model_dump(mode="json") | {
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "employees": db.scalar(select(func.count(Employee.id)).where(Employee.consultancy_id == c.id)) or 0,
        "open_requests": db.scalar(
            select(func.count(LetterRequest.id)).where(
                LetterRequest.requested_by_consultancy_id == c.id, LetterRequest.status.in_(workflow.OPEN_STATUSES)
            )
        ) or 0,
        "documents": db.scalar(select(func.count()).select_from(scoped_letters(db, user).subquery())) or 0,
    }


@router.get("/me")
def my_profile(db: Session = Depends(get_db), user: User = Depends(require_consultancy)) -> dict:
    return _profile(db, _own_consultancy(db, user), user)


@router.patch("/me")
def update_my_profile(
    body: ConsultancyPatch, request: Request, db: Session = Depends(get_db), user: User = Depends(require_consultancy)
) -> dict:
    c = _own_consultancy(db, user)
    changes = body.model_dump(exclude_unset=True)
    attempted = sorted(k for k in LOCKED_PROFILE_FIELDS if k in changes and changes[k] != getattr(c, k))
    if attempted:
        raise AppError(403, "FIELD_LOCKED", "Name and account status can only be changed by an administrator.", attempted)
    editable = {k: v for k, v in changes.items() if k not in LOCKED_PROFILE_FIELDS}
    old = {k: getattr(c, k) for k in editable}
    changed = [k for k, v in editable.items() if v != old[k]]
    for k in changed:
        setattr(c, k, editable[k])
    if changed:
        audit.log(db, request, user, "CONSULTANCY_PROFILE_UPDATED", "consultancy", c.id,
                  old={k: old[k] for k in changed}, new={k: editable[k] for k in changed})
        events.consultancy_profile_updated(db, c, user, changed)
    db.commit()
    return _profile(db, c, user)


@router.patch("/{consultancy_id}")
def patch_consultancy(
    consultancy_id: int, body: ConsultancyPatch, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    c = db.get(Consultancy, consultancy_id)
    if c is None:
        raise AppError(404, "NOT_FOUND", "Consultancy not found.")
    changes = body.model_dump(exclude_unset=True)
    old = {k: getattr(c, k) for k in changes}
    for k, v in changes.items():
        setattr(c, k, v)
    if "is_active" in changes:  # disabling a consultancy also disables its login account
        c.user.is_active = bool(changes["is_active"])
        if not c.user.is_active:
            c.user.token_version = (c.user.token_version or 0) + 1  # end any sign-in that is still open
        audit.log(db, request, admin, "ACCOUNT_ENABLED" if c.is_active else "ACCOUNT_DISABLED", "user", c.user_id)
    audit.log(db, request, admin, "CONSULTANCY_UPDATED", "consultancy", c.id, old=old, new=changes)
    db.commit()
    return ConsultancyOut.model_validate(c).model_dump(mode="json")
