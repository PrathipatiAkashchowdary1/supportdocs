"""Central ownership / visibility rules. Every query for employee-owned data goes through here."""
from typing import Any

from sqlalchemy import ColumnElement, Select, false, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Consultancy, Employee, Letter, LetterRequest, LetterStatus, Role, User


def consultancy_id_for(db: Session, user: User) -> int | None:
    if user.role != Role.CONSULTANCY:
        return None
    return db.execute(select(Consultancy.id).where(Consultancy.user_id == user.id)).scalar_one_or_none()


def employee_owner_filter(db: Session, user: User) -> ColumnElement[bool] | None:
    """None means unrestricted (admin)."""
    if user.role == Role.ADMIN:
        return None
    if user.role == Role.USER:
        return Employee.user_id == user.id
    cid = consultancy_id_for(db, user)
    return Employee.consultancy_id == cid if cid is not None else false()


def scoped_employees(db: Session, user: User) -> Select[Any]:
    stmt = select(Employee)
    f = employee_owner_filter(db, user)
    return stmt if f is None else stmt.where(f)


def get_employee_or_404(db: Session, user: User, employee_id: int) -> Employee:
    # 404 (not 403) so that IDs of other tenants' records are not confirmable.
    emp = db.execute(scoped_employees(db, user).where(Employee.id == employee_id)).unique().scalar_one_or_none()
    if emp is None:
        raise AppError(404, "NOT_FOUND", "Employee not found.")
    return emp


def _owned_employee_ids(db: Session, user: User):  # type: ignore[no-untyped-def]
    f = employee_owner_filter(db, user)
    return select(Employee.id).where(f) if f is not None else None


def scoped_requests(db: Session, user: User) -> Select[Any]:
    stmt = select(LetterRequest)
    ids = _owned_employee_ids(db, user)
    return stmt if ids is None else stmt.where(LetterRequest.employee_id.in_(ids))


def get_request_or_404(db: Session, user: User, request_id: int) -> LetterRequest:
    r = db.execute(scoped_requests(db, user).where(LetterRequest.id == request_id)).unique().scalar_one_or_none()
    if r is None:
        raise AppError(404, "NOT_FOUND", "Letter request not found.")
    return r


def scoped_letters(db: Session, user: User) -> Select[Any]:
    """Non-admins only ever see AVAILABLE letters of their own employees."""
    stmt = select(Letter)
    ids = _owned_employee_ids(db, user)
    if ids is None:
        return stmt
    return stmt.where(Letter.employee_id.in_(ids), Letter.status == LetterStatus.AVAILABLE)


def get_letter_or_404(db: Session, user: User, letter_id: int) -> Letter:
    letter = db.execute(scoped_letters(db, user).where(Letter.id == letter_id)).unique().scalar_one_or_none()
    if letter is None:
        raise AppError(404, "NOT_FOUND", "Letter not found.")
    return letter
