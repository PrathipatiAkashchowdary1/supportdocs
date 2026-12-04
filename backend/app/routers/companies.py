from fastapi import APIRouter, Depends, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Company, Role, User
from app.routers.deps import current_user, require_admin
from app.schemas.schemas import CompanyCreate, CompanyOut, CompanyPatch
from app.services import audit
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/companies", tags=["companies"])


@router.get("")
def list_companies(
    q: str | None = None, is_active: bool | None = None, page: PageParams = Depends(),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    stmt = select(Company).order_by(Company.name)
    if user.role != Role.ADMIN:  # non-admins only ever see active companies (for term dropdowns)
        stmt = stmt.where(Company.is_active.is_(True))
    elif is_active is not None:
        stmt = stmt.where(Company.is_active == is_active)
    if q:
        stmt = stmt.where(or_(Company.name.ilike(f"%{q}%"), Company.code.ilike(f"%{q}%")))
    return paginate(db, stmt, page, CompanyOut)


@router.post("", status_code=201)
def create_company(
    body: CompanyCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    code = body.code.upper()
    if db.execute(select(Company.id).where(or_(Company.name == body.name, Company.code == code))).first():
        raise AppError(409, "COMPANY_EXISTS", "A company with that name or code already exists.")
    c = Company(**{**body.model_dump(), "code": code})
    db.add(c)
    db.flush()
    audit.log(db, request, admin, "COMPANY_CREATED", "company", c.id, new=body.model_dump())
    db.commit()
    return CompanyOut.model_validate(c).model_dump(mode="json")


@router.patch("/{company_id}")
def patch_company(
    company_id: int, body: CompanyPatch, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    c = db.get(Company, company_id)
    if c is None:
        raise AppError(404, "NOT_FOUND", "Company not found.")
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes and db.execute(
        select(Company.id).where(Company.name == changes["name"], Company.id != c.id)
    ).first():
        raise AppError(409, "COMPANY_EXISTS", "A company with that name already exists.")
    old = {k: getattr(c, k) for k in changes}
    for k, v in changes.items():
        setattr(c, k, v)
    audit.log(db, request, admin, "COMPANY_UPDATED", "company", c.id, old=old, new=changes)
    db.commit()
    return CompanyOut.model_validate(c).model_dump(mode="json")
