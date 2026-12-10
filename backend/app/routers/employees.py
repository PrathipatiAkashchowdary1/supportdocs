from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.database.session import get_db
from app.models import Company, Consultancy, Employee, EmployeeTerm, OwnerType, Role, User
from app.routers.deps import current_user
from app.schemas.schemas import (
    EmployeeCreate,
    EmployeeDetail,
    EmployeeOut,
    EmployeePatch,
    TermCreate,
    TermOut,
    TermPatch,
)
from app.services import audit, employee_ids, events, plan_requests, plans
from app.services.access import consultancy_id_for, get_employee_or_404, scoped_employees
from app.services.pagination import PageParams, paginate

router = APIRouter(prefix="/api/employees", tags=["employees"])


# Only an ADMIN may fill or change these. Enforced here (server side); the UI merely mirrors it.
LOCKED_EMPLOYEE_FIELDS = {"employee_code"}
LOCKED_TERM_FIELDS = {"employee_code", "company_id"}


def _enforce_locked(user: User, changes: dict, locked: set[str], current: object | None = None) -> None:
    if user.role == Role.ADMIN:
        return
    attempted = sorted(
        k for k in locked if k in changes and changes[k] != (getattr(current, k, None) if current is not None else None)
    )
    if attempted:
        raise AppError(
            403, "FIELD_LOCKED", "Employee ID and Company ID can only be set or changed by an administrator.", attempted
        )


def _snapshot(obj: object, keys: list[str]) -> dict:
    return {k: getattr(obj, k) for k in keys}


@router.get("")
def list_employees(
    q: str | None = None, status: str | None = None, consultancy_id: int | None = None, payment_status: str | None = None,
    company_id: int | None = None, page: PageParams = Depends(),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    stmt = scoped_employees(db, user).options(selectinload(Employee.terms)).order_by(Employee.id.desc())
    if q:
        stmt = stmt.where(or_(Employee.full_name.ilike(f"%{q}%"), Employee.employee_code.ilike(f"%{q}%")))
    if status:
        stmt = stmt.where(Employee.employment_status == status)
    if payment_status:
        paid = select(EmployeeTerm.employee_id).where(EmployeeTerm.payment_status == payment_status)
        stmt = stmt.where(Employee.id.in_(paid))
    if consultancy_id is not None and user.role == Role.ADMIN:
        stmt = stmt.where(Employee.consultancy_id == consultancy_id)
    if company_id is not None:
        stmt = stmt.where(Employee.id.in_(select(EmployeeTerm.employee_id).where(EmployeeTerm.company_id == company_id)))
    return paginate(db, stmt, page, EmployeeOut)


@router.post("", status_code=201)
def create_employee(
    body: EmployeeCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    data = body.model_dump(exclude={"owner_user_id", "owner_consultancy_id"})
    _enforce_locked(user, data, LOCKED_EMPLOYEE_FIELDS)
    if user.role == Role.USER:
        # Ownership comes from the token. One employee per user (also enforced by a DB unique constraint).
        if db.execute(select(Employee.id).where(Employee.user_id == user.id)).first():
            raise AppError(409, "EMPLOYEE_ALREADY_EXISTS", "You already have an employee profile.")
        owner = {"owner_type": OwnerType.USER, "user_id": user.id}
    elif user.role == Role.CONSULTANCY:
        cid = consultancy_id_for(db, user)
        if cid is None:
            raise AppError(403, "FORBIDDEN", "Consultancy account is not configured.")
        owner = {"owner_type": OwnerType.CONSULTANCY, "consultancy_id": cid}
    else:
        if (body.owner_user_id is None) == (body.owner_consultancy_id is None):
            raise AppError(422, "OWNER_REQUIRED", "Provide exactly one of owner_user_id or owner_consultancy_id.")
        if body.owner_user_id is not None:
            owner_user = db.get(User, body.owner_user_id)
            if owner_user is None or owner_user.role != Role.USER:
                raise AppError(422, "INVALID_OWNER", "owner_user_id must reference a USER account.")
            if db.execute(select(Employee.id).where(Employee.user_id == owner_user.id)).first():
                raise AppError(409, "EMPLOYEE_ALREADY_EXISTS", "That user already has an employee profile.")
            owner = {"owner_type": OwnerType.USER, "user_id": owner_user.id}
        else:
            if db.get(Consultancy, body.owner_consultancy_id) is None:
                raise AppError(422, "INVALID_OWNER", "Unknown consultancy.")
            owner = {"owner_type": OwnerType.CONSULTANCY, "consultancy_id": body.owner_consultancy_id}
    emp = Employee(**data, **owner)
    db.add(emp)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "EMPLOYEE_ALREADY_EXISTS", "An employee profile already exists for this owner.") from exc
    audit.log(db, request, user, "EMPLOYEE_CREATED", "employee", emp.id, new=data)
    events.employee_created(db, emp, user)
    db.commit()
    return EmployeeDetail.model_validate(emp).model_dump(mode="json")


@router.get("/{employee_id}")
def get_employee(employee_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    return EmployeeDetail.model_validate(get_employee_or_404(db, user, employee_id)).model_dump(mode="json")


@router.patch("/{employee_id}")
def update_employee(
    employee_id: int, body: EmployeePatch, request: Request, db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    emp = get_employee_or_404(db, user, employee_id)
    changes = body.model_dump(exclude_unset=True)
    _enforce_locked(user, changes, LOCKED_EMPLOYEE_FIELDS, emp)
    if changes.get("full_name") is None and "full_name" in changes:
        raise AppError(422, "VALIDATION_ERROR", "full_name cannot be empty.")
    old = _snapshot(emp, list(changes))
    for k, v in changes.items():
        setattr(emp, k, v)
    audit.log(db, request, user, "EMPLOYEE_UPDATED", "employee", emp.id, old=old, new=changes)
    events.employee_updated(db, emp, user, [k for k in changes if changes[k] != old[k]])
    db.commit()
    return EmployeeDetail.model_validate(emp).model_dump(mode="json")


# ---- terms ----
def _check_term(db: Session, data: dict) -> None:
    cid = data.get("company_id")
    if cid is not None:
        c = db.get(Company, cid)
        if c is None or not c.is_active:
            raise AppError(422, "INVALID_COMPANY", "Select an active company.")


def _check_plan(user: User, changes: dict, term: EmployeeTerm | None = None) -> None:
    """A term's plan must be a listed plan. Once its payment is waiting or verified, only an administrator may change it."""
    if "plan_code" not in changes:
        return
    code = changes["plan_code"] or None
    changes["plan_code"] = code
    if code is not None and plans.get(code) is None:
        raise AppError(422, "INVALID_PLAN", "Choose one of the listed plans.",
                       [{"field": "plan_code", "message": "Choose one of the listed plans."}])
    if (term is not None and code != term.plan_code and user.role != Role.ADMIN
            and term.payment_status in (plans.PENDING, plans.APPROVED, plans.EXEMPT)):
        raise AppError(409, "PLAN_LOCKED", "This term's plan is already paid for. Contact the administrator to change it.")


def _check_dates(joining, leaving) -> None:  # type: ignore[no-untyped-def]
    if joining and leaving and leaving < joining:
        raise AppError(422, "INVALID_DATES", "Leaving date cannot be before joining date.")


@router.get("/{employee_id}/terms")
def list_terms(employee_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    emp = get_employee_or_404(db, user, employee_id)
    return [TermOut.model_validate(t).model_dump(mode="json") for t in emp.terms]


@router.post("/{employee_id}/terms", status_code=201)
def create_term(
    employee_id: int, body: TermCreate, request: Request, db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    emp = get_employee_or_404(db, user, employee_id)
    data = body.model_dump()
    _enforce_locked(user, data, LOCKED_TERM_FIELDS)
    _check_term(db, data)
    _check_plan(user, data)
    _check_dates(body.joining_date, body.leaving_date)
    if data["term_number"] is None:
        data["term_number"] = (
            db.execute(select(func.max(EmployeeTerm.term_number)).where(EmployeeTerm.employee_id == emp.id)).scalar() or 0
        ) + 1
    term = EmployeeTerm(employee_id=emp.id, **data)
    db.add(term)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "TERM_EXISTS", f"Term {data['term_number']} already exists for this employee.") from exc
    audit.log(db, request, user, "TERM_CREATED", "employee_term", term.id, new={**data, "employee_id": emp.id})
    events.term_created(db, emp, user, term.term_number)
    _auto_employee_id(db, request, user, emp, term)
    db.commit()
    db.refresh(term)
    return TermOut.model_validate(term).model_dump(mode="json")


def _auto_employee_id(db: Session, request: Request, user: User, emp: Employee, term: EmployeeTerm) -> None:
    """A term with a company but no Employee ID gets one (consultancies and users never enter it)."""
    if term.company_id is None:
        return
    code = employee_ids.ensure(db, emp, term, db.get(Company, term.company_id))
    if code:
        audit.log(db, request, user, "EMPLOYEE_ID_ASSIGNED", "employee_term", term.id,
                  new={"employee_id": emp.id, "term": term.term_number, "employee_code": code, "automatic": True})


@router.patch("/{employee_id}/terms/{term_id}")
def update_term(
    employee_id: int, term_id: int, body: TermPatch, request: Request, db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    emp = get_employee_or_404(db, user, employee_id)
    term = db.get(EmployeeTerm, term_id)
    if term is None or term.employee_id != emp.id:
        raise AppError(404, "NOT_FOUND", "Term not found.")
    changes = body.model_dump(exclude_unset=True)
    _enforce_locked(user, changes, LOCKED_TERM_FIELDS, term)
    _check_term(db, changes)
    _check_plan(user, changes, term)
    _check_dates(changes.get("joining_date", term.joining_date), changes.get("leaving_date", term.leaving_date))
    old = _snapshot(term, list(changes))
    for k, v in changes.items():
        setattr(term, k, v)
    audit.log(db, request, user, "TERM_UPDATED", "employee_term", term.id, old=old, new=changes)
    events.term_updated(db, emp, user, term.term_number, [k for k in changes if changes[k] != old[k]])
    if "company_id" in changes:  # only when a company is set, so an admin who clears the ID on purpose is not overridden
        _auto_employee_id(db, request, user, emp, term)
    requested = 0
    if term.payment_status == plans.APPROVED and term.plan_code and "plan_code" in changes and old["plan_code"] != term.plan_code:
        # An administrator moved a paid term to another plan: request the documents the new plan adds.
        db.flush()
        requested = plan_requests.raise_for_term(
            db, request, user, emp, term, term.plan_code, f"TERM-{term.id}-PLAN",
            f"Requested automatically: term {term.term_number} moved to {plans.label(term.plan_code)}")
    db.commit()
    db.refresh(term)
    return {**TermOut.model_validate(term).model_dump(mode="json"), "requests_created": requested}
