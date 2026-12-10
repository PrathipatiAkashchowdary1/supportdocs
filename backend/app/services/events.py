"""Workflow event catalog: who is told what, for every event.

Every in-app notification is raised from here so recipients, wording, category and link are defined in one place.
Rules that apply to all events:

* the person who performed the action is never notified about it;
* nobody is notified about data they cannot see (recipients are the requester, the employee's owner, or administrators);
* messages name the record and the kind of change, not the values that changed;
* repeated edits within a few minutes collapse into one unread notification instead of spamming.

``link`` values are relative to the recipient's portal (``/admin``, ``/consultancy`` or ``/user``).
"""
from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Consultancy, Employee, Letter, LetterRequest, Role, User
from app.services.workflow import notify, notify_admins

REQUEST, DOCUMENT, EMPLOYEE, PAYMENT = "request", "document", "employee", "payment"

_FIELD_LABELS = {
    "contact_name": "contact name", "contact_phone": "contact phone", "contact_email": "contact email",
    "full_name": "name", "email": "email", "phone": "phone", "gender": "gender", "date_of_birth": "date of birth",
    "address": "address", "designation": "designation", "department": "department", "employment_status": "status",
    "employee_code": "Employee ID", "company_id": "company", "joining_date": "joining date", "leaving_date": "leaving date",
    "employment_type": "employment type", "salary": "salary", "status": "status", "term_number": "term number",
}


def _labels(fields: Iterable[str]) -> str:
    names = sorted({_FIELD_LABELS.get(f, f.replace("_", " ")) for f in fields})
    return ", ".join(names)


def _owner_user_ids(emp: Employee) -> list[int]:
    """The login account(s) that own an employee: the user themself, or the consultancy's account."""
    if emp.user_id is not None:
        return [emp.user_id]
    if emp.consultancy is not None:
        return [emp.consultancy.user_id]
    return []


def _employee_link(db: Session, user_id: int, emp: Employee) -> str:
    u = db.get(User, user_id)
    return "profile" if u is not None and u.role == Role.USER else f"employees/{emp.id}"


def _tell_owners(db: Session, emp: Employee, actor: User, title: str, message: str, kind: str = "info") -> None:
    for uid in _owner_user_ids(emp):
        if uid != actor.id:
            notify(db, uid, title, message, kind, _employee_link(db, uid, emp), EMPLOYEE, coalesce=True)


def _tell_admins_if_not_admin(db: Session, emp: Employee, actor: User, title: str, message: str) -> None:
    if actor.role != Role.ADMIN:
        notify_admins(db, title, message, "info", f"employees/{emp.id}", EMPLOYEE, exclude=actor.id, coalesce=True)


def _requester(db: Session, req: LetterRequest, actor: User, title: str, message: str, kind: str, category: str = REQUEST) -> None:
    if req.requested_by_user_id != actor.id:
        notify(db, req.requested_by_user_id, title, message, kind, f"requests/{req.id}", category)


def _what(req: LetterRequest) -> str:
    return f"{req.request_number}: {req.letter_type} for {req.employee.full_name}"


# ------------------------------------------------------------------ requests
def request_submitted(db: Session, req: LetterRequest, actor: User) -> None:
    if actor.role == Role.ADMIN:
        return
    notify_admins(db, "New document request", _what(req), "info", f"requests/{req.id}", REQUEST)
    notify(db, actor.id, "Request submitted", f"{_what(req)} was sent for review. You'll be notified when it changes.",
           "success", f"requests/{req.id}", REQUEST)


def batch_submitted(db: Session, actor: User, created: int) -> None:
    if actor.role == Role.ADMIN or created == 0:
        return
    s = "s" if created != 1 else ""
    notify_admins(db, "New document requests", f"{created} request{s} submitted in one batch.", "info", "requests", REQUEST)
    notify(db, actor.id, "Requests submitted", f"{created} request{s} sent for review. Each is approved or rejected separately.",
           "success", "requests", REQUEST)


def review_started(db: Session, req: LetterRequest, admin: User) -> None:
    _requester(db, req, admin, "Request under review", _what(req), "info")


def approved(db: Session, req: LetterRequest, admin: User) -> None:
    _requester(db, req, admin, "Request approved", f"{_what(req)} was approved.", "success")


def rejected(db: Session, req: LetterRequest, admin: User, reason: str) -> None:
    _requester(db, req, admin, "Request rejected", f"{req.request_number}: {reason}", "error")


def request_edited(db: Session, req: LetterRequest, admin: User, fields: Iterable[str]) -> None:
    if req.requested_by_user_id != admin.id:
        notify(db, req.requested_by_user_id, "Request updated", f"{req.request_number}: an administrator changed {_labels(fields)}.",
               "info", f"requests/{req.id}", REQUEST, coalesce=True)


def cancelled(db: Session, req: LetterRequest, actor: User) -> None:
    if actor.role == Role.ADMIN:
        _requester(db, req, actor, "Request cancelled", f"{_what(req)} was cancelled by an administrator.", "warning")
    else:
        notify_admins(db, "Request cancelled", f"{_what(req)} was cancelled by the requester.", "info", f"requests/{req.id}", REQUEST,
                      exclude=actor.id)


def regeneration_requested(db: Session, req: LetterRequest, actor: User) -> None:
    if actor.role != Role.ADMIN:
        notify_admins(db, "Regeneration requested", _what(req), "warning", f"requests/{req.id}", REQUEST, exclude=actor.id)


# ------------------------------------------------------------------ documents
def generated(db: Session, req: LetterRequest, admin: User, letter: Letter) -> None:
    _requester(db, req, admin, "Document generated", f"{_what(req)} is ready ({letter.letter_number}).", "success", DOCUMENT)


def payslips_generated(db: Session, req: LetterRequest, admin: User, count: int) -> None:
    _requester(db, req, admin, "Documents generated", f"{req.request_number}: {count} payslip{'s' if count != 1 else ''} are ready.",
               "success", DOCUMENT)


def regenerated(db: Session, req: LetterRequest, admin: User, letter: Letter) -> None:
    _requester(db, req, admin, "Document regenerated", f"{_what(req)}: {letter.letter_number} replaces the previous version.",
               "success", DOCUMENT)


def letter_revoked(db: Session, req: LetterRequest | None, admin: User, letter: Letter) -> None:
    if req is not None:
        _requester(db, req, admin, "Document withdrawn", f"{letter.letter_number} ({letter.letter_type}) is no longer available.",
                   "warning", DOCUMENT)


# ------------------------------------------------------------------ consultancy account
def consultancy_profile_updated(db: Session, consultancy: Consultancy, actor: User, fields: Iterable[str]) -> None:
    fields = list(fields)
    if fields:
        notify_admins(db, "Consultancy profile updated", f"{consultancy.name}: {_labels(fields)} updated.", "info", "consultancies",
                      "general", exclude=actor.id, coalesce=True)


# ------------------------------------------------------------------ employees & terms
def employee_created(db: Session, emp: Employee, actor: User) -> None:
    _tell_admins_if_not_admin(db, emp, actor, "Employee added", f"{emp.full_name} was added.")
    _tell_owners(db, emp, actor, "Employee added", f"An administrator added {emp.full_name} to your employees.")


def employees_imported(db: Session, actor: User, owner: Consultancy, count: int) -> None:
    """One notification for the whole batch, never one per employee."""
    if count == 0:
        return
    noun = "employee" if count == 1 else "employees"
    if actor.role == Role.ADMIN:
        if owner.user_id != actor.id:
            message = f"An administrator imported {count} {noun} into your account."
            notify(db, owner.user_id, "Employees imported", message, "info", "employees", EMPLOYEE)
    else:
        notify_admins(db, "Employees imported", f"{owner.name} imported {count} {noun}.", "info", "employees", EMPLOYEE, exclude=actor.id)


def employee_updated(db: Session, emp: Employee, actor: User, fields: Iterable[str]) -> None:
    fields = list(fields)
    if not fields:
        return
    msg = f"{emp.full_name}: {_labels(fields)} updated."
    if actor.role == Role.ADMIN:
        assigned = "employee_code" in fields
        _tell_owners(db, emp, actor, "Employee ID assigned" if assigned else "Employee updated", msg, "success" if assigned else "info")
    else:
        _tell_admins_if_not_admin(db, emp, actor, "Employee updated", msg)


def term_created(db: Session, emp: Employee, actor: User, term_number: int) -> None:
    msg = f"{emp.full_name}: term {term_number} was added."
    if actor.role == Role.ADMIN:
        _tell_owners(db, emp, actor, "Employment term added", msg)
    else:
        _tell_admins_if_not_admin(db, emp, actor, "Employment term added", msg)


def term_updated(db: Session, emp: Employee, actor: User, term_number: int, fields: Iterable[str]) -> None:
    fields = list(fields)
    if not fields:
        return
    msg = f"{emp.full_name}, term {term_number}: {_labels(fields)} updated."
    if actor.role == Role.ADMIN:
        assigned = bool({"employee_code", "company_id"} & set(fields))
        _tell_owners(db, emp, actor, "Employee ID / company assigned" if assigned else "Employment term updated", msg,
                     "success" if assigned else "info")
    else:
        _tell_admins_if_not_admin(db, emp, actor, "Employment term updated", msg)


# ------------------------------------------------------------------ registration payments
# Payment notifications open Payment history (``payments``) in every portal and are never merged with other notices.
def _docs(n: int) -> str:
    return f"{n} document request{'s' if n != 1 else ''}"


def _inr(amount: object) -> str:
    return f"₹{amount:,.0f}" if isinstance(amount, int | float | Decimal) else f"₹{amount}"


def _tell_payment_owners(db: Session, emp: Employee, actor: User, title: str, message: str, kind: str) -> None:
    for uid in _owner_user_ids(emp):
        if uid != actor.id:
            notify(db, uid, title, message, kind, "payments", PAYMENT)


def payment_submitted(db: Session, emp: Employee, actor: User, plan_label: str, utr: str | None, amount: object,
                      requested: int) -> None:
    """A consultancy or user submitted a UTR: the admins verify it; the payer gets a receipt."""
    if actor.role == Role.ADMIN:
        return
    notify_admins(db, "Payment to verify", f"{emp.full_name}: {_inr(amount)} for {plan_label}, UTR {utr}. "
                  f"{_docs(requested)} came with it.", "warning", "payments", PAYMENT, exclude=actor.id)
    notify(db, actor.id, "Payment submitted", f"{emp.full_name}: {_inr(amount)} for {plan_label}, UTR {utr}. "
           f"{_docs(requested)} went to the administrator, who verifies the payment first.", "info", "payments", PAYMENT)


def payment_reviewed(db: Session, emp: Employee, admin: User, approved: bool, plan_label: str, note: str | None,
                     amount: object, cancelled: int = 0, recorded: bool = False) -> None:
    """Tell the employee's owner the outcome (also when an administrator records a payment for them)."""
    if approved:
        what = "recorded by the administrator" if recorded else "verified"
        _tell_payment_owners(db, emp, admin, "Payment recorded" if recorded else "Payment verified",
                             f"{emp.full_name}: {_inr(amount)} for {plan_label} was {what}. The plan is active and its "
                             "documents are with the administrator.", "success")
    else:
        reason = f" Reason: {note}." if note else ""
        withdrawn = f" {_docs(cancelled)} sent with it {'were' if cancelled != 1 else 'was'} withdrawn." if cancelled else ""
        _tell_payment_owners(db, emp, admin, "Payment not verified",
                             f"{emp.full_name}: {_inr(amount)} for {plan_label} could not be verified.{reason}{withdrawn} "
                             "Pay again from the employee’s Plans & payments.", "error")
