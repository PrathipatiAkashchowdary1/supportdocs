"""Registration plans and UPI payments.

Flow for a consultancy or an individual user: create the employee, compare the plans, add one or more terms each with its
plan, pay the total of those plans by UPI (QR code drawn from the UPI ID in Settings) and submit the UTR number. One payment
(one UTR) can pay for several terms. An administrator verifies the UTR and approves or rejects it for all its terms; an
approved term's plan decides which documents can be requested for that term (enforced in routers/requests.py).
"""
import re
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import (
    Employee,
    EmployeePayment,
    EmployeePaymentItem,
    EmployeeTerm,
    LetterRequest,
    RequestStatus,
    Role,
    SiteContent,
    User,
)
from app.routers.deps import current_user, require_admin
from app.schemas.schemas import EmployeeDetail, PaymentCreate, PaymentOut, PaymentReview
from app.services import app_settings, audit, events, plan_requests, plans, qr, workflow
from app.services.access import employee_owner_filter, get_employee_or_404
from app.services.pagination import PageParams, paginate

router = APIRouter(tags=["payments"])

UTR_RE = re.compile(r"^[A-Z0-9]{12,22}$")


def _plan_or_422(code: str) -> plans.Plan:
    plan = plans.get(code)
    if plan is None:
        raise AppError(422, "INVALID_PLAN", "Choose one of the listed plans.")
    return plan


def _terms_to_pay(emp: Employee, term_ids: list[int], is_admin: bool) -> list[EmployeeTerm]:
    """The terms a payment is for: the given ones, or every term still to be paid (unpaid or rejected)."""
    by_id = {t.id: t for t in emp.terms}
    if term_ids:
        missing = [i for i in term_ids if i not in by_id]
        if missing:
            raise AppError(404, "NOT_FOUND", "Term not found.")
        terms = [by_id[i] for i in dict.fromkeys(term_ids)]
    else:
        terms = [t for t in emp.terms if t.payment_status in (plans.UNPAID, plans.REJECTED)]
        if not terms:
            raise AppError(422, "NOTHING_TO_PAY", "Every term of this employee is already paid or waiting for verification.")
    for t in sorted(terms, key=lambda t: t.term_number):
        if t.payment_status == plans.PENDING:
            raise AppError(409, "PAYMENT_PENDING", f"A payment for term {t.term_number} is already waiting for verification.")
        if t.payment_status in (plans.APPROVED, plans.EXEMPT) and not is_admin:
            raise AppError(409, "ALREADY_PAID", f"Term {t.term_number}'s plan is already active. Contact the administrator to change it.")
    return sorted(terms, key=lambda t: t.term_number)


def _priced(terms: list[EmployeeTerm]) -> list[tuple[EmployeeTerm, plans.Plan]]:
    out = []
    for t in terms:
        plan = plans.get(t.plan_code)
        if plan is None:
            raise AppError(422, "PLAN_REQUIRED", f"Choose a plan for term {t.term_number} first.")
        out.append((t, plan))
    return out


def _batch(pay: EmployeePayment) -> str:
    """Batch id of the letter requests raised with a payment, so they can be found again (e.g. cancelled on rejection)."""
    return f"PAYMENT-{pay.id}"


def _raise_plan_requests(db: Session, http: Request, pay: EmployeePayment) -> int:
    """Send the documents of each paid term's plan to the administrator, on behalf of whoever paid."""
    emp, payer = pay.employee, pay.submitter
    created = sum(
        plan_requests.raise_for_term(db, http, payer, emp, item.term, item.plan_code, _batch(pay),
                                     f"Requested automatically with {plans.label(item.plan_code)} for term {item.term_number}",
                                     {"payment_id": pay.id})
        for item in pay.items
    )
    return created  # the payment notifications say how many were requested


def _cancel_plan_requests(db: Session, http: Request, admin: User, pay: EmployeePayment) -> int:
    """A rejected payment withdraws the requests raised with it that nobody has approved yet."""
    reqs = db.execute(select(LetterRequest).where(
        LetterRequest.batch_id == _batch(pay), LetterRequest.status.in_(workflow.PRE_APPROVAL))).unique().scalars().all()
    for req in reqs:
        workflow.record(db, req, RequestStatus.CANCELLED, admin, "Cancelled because the payment was not verified")
        audit.log(db, http, admin, "REQUEST_CANCELLED", "letter_request", req.id,
                  new={"request_number": req.request_number, "payment_id": pay.id})
    return len(reqs)


def _out(p: EmployeePayment) -> dict:
    return PaymentOut.model_validate(p).model_dump(mode="json")


def upi_uri(upi_id: str, payee: str, amount: str, note: str) -> str:
    return (f"upi://pay?pa={quote(upi_id, safe='@.')}&pn={quote(payee or upi_id)}&am={amount}&cu=INR"
            f"&tn={quote(note)}")


@router.get("/api/plans")
def list_plans(_: User = Depends(current_user)) -> dict:
    cfg = app_settings.current()
    return {**plans.catalog(), "upi_configured": bool(cfg.upi_id)}


class PlanEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str | None = Field(default=None, max_length=20)  # empty for a new plan: a code is assigned
    name: str | None = Field(default=None, max_length=40)
    category: str = Field(min_length=1, max_length=40)
    amount: Decimal = Field(ge=0, le=plans.MAX_AMOUNT, decimal_places=2)
    features: list[str] = Field(max_length=200)


class FeatureEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    key: str | None = Field(default=None, max_length=40)  # empty for a new item: a key is assigned
    label: str = Field(min_length=1, max_length=60)
    letter_types: list[str] = Field(default_factory=list, max_length=20)


_MAX_PLANS, _MAX_ITEMS = plans.MAX_PLANS, plans.MAX_CUSTOM_FEATURES  # the field below is also called "plans"


class PlansIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plans: list[PlanEdit] = Field(min_length=1, max_length=_MAX_PLANS)
    features: list[FeatureEdit] = Field(default_factory=list, max_length=_MAX_ITEMS)  # the added items only


def _plans_in_use(db: Session) -> set[str]:
    """Plan codes some employment term or payment refers to: those plans cannot be removed."""
    used = set(db.scalars(select(EmployeeTerm.plan_code).where(EmployeeTerm.plan_code.is_not(None)).distinct()))
    used |= set(db.scalars(select(EmployeePaymentItem.plan_code).distinct()))
    return {c for c in used if c}


def _plan_payload(db: Session) -> dict:
    return {"values": plans.catalog(), "defaults": plans.catalog(plans.DEFAULT_CATALOG), "in_use": sorted(_plans_in_use(db)),
            "limits": {"plans": plans.MAX_PLANS, "features": plans.MAX_CUSTOM_FEATURES}}


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


@router.get("/api/admin/plans")
def get_plan_settings(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    """The plans and included items in effect, the original ones (for "Restore"), and which plans are in use."""
    return _plan_payload(db)


@router.put("/api/admin/plans")
def put_plan_settings(body: PlansIn, request: Request, db: Session = Depends(get_db),
                      admin: User = Depends(require_admin)) -> dict:
    """Replace the plans and the added "Included" items. New prices apply to payments made from now on."""
    # included items: the built-in ones always exist; added ones get a key from their label
    features: list[dict] = []
    keys = set(plans.BUILTIN_KEYS)
    for i, f in enumerate(body.features):
        # the page sends a key for a new item (plans tick it before it is saved); keep it when well-formed and free
        key = f.key if f.key and re.fullmatch(r"x_[a-z0-9_]{1,38}", f.key) else None
        if key is None or key in keys:
            stem = "x_" + (re.sub(r"[^a-z0-9]+", "_", f.label.lower()).strip("_")[:30] or "item")
            key, n = stem, 2
            while key in keys:
                key, n = f"{stem}_{n}", n + 1
        if f.label.lower() in {x["label"].lower() for x in features} | {x.label.lower() for x in plans.FEATURES}:
            raise _invalid(f"features.{i}.label", f"“{f.label}” is already in the list.")
        types = sorted({t.strip()[:100] for t in f.letter_types if t.strip()})
        keys.add(key)
        features.append({"key": key, "label": f.label, "letter_types": types})

    # plans: existing codes are kept; new plans get the next free PLAN_n
    used_codes = {p.code for p in body.plans if p.code}
    if len(used_codes) != len([p for p in body.plans if p.code]):
        raise AppError(422, "INVALID_PLANS", "Each plan may appear only once.")
    missing = sorted(_plans_in_use(db) - used_codes)
    if missing:
        names = ", ".join(plans.label(c) for c in missing)
        raise AppError(409, "PLAN_IN_USE", f"{names} cannot be removed: employees or payments use it.")
    taken = set(used_codes) | {p.code for p in plans.current()}
    n = 1
    out: list[dict] = []
    for i, p in enumerate(body.plans):
        unknown = [k for k in p.features if k not in keys]
        if unknown:
            raise _invalid(f"plans.{i}.features", f"Unknown item: {', '.join(unknown)}")
        code = p.code
        if not code:
            while f"PLAN_{n}" in taken:
                n += 1
            code = f"PLAN_{n}"
            taken.add(code)
        out.append({"code": code, "name": p.name or code.replace("PLAN_", "Plan "), "category": p.category,
                    "amount": f"{p.amount:.2f}", "features": sorted(set(p.features))})
    names = [x["name"].lower() for x in out]
    dup = next((x for x in names if names.count(x) > 1), None)
    if dup:
        raise AppError(422, "INVALID_PLANS", f"Two plans are called “{dup}”. Give each plan its own name.")

    value = {"version": plans.STORE_VERSION, "plans": out, "features": features}
    before = plans.catalog()
    row = db.get(SiteContent, plans.STORE_KEY)
    if row is None:
        db.add(SiteContent(key=plans.STORE_KEY, value=value, updated_by=admin.id))
    else:
        row.value, row.updated_by = value, admin.id
    db.flush()
    plans.invalidate()
    after = plans.catalog(plans._apply(value))
    if after != before:
        audit.log(db, request, admin, "PLANS_UPDATED", "site", None,
                  new={"plans": [p["code"] for p in after["plans"]], "added_items": [f["label"] for f in features]})
    db.commit()
    plans.invalidate()
    return _plan_payload(db)


def _qr(emp: Employee, term_ids: list[int], user: User) -> dict:
    priced = _priced(_terms_to_pay(emp, term_ids, user.role == Role.ADMIN))
    cfg = app_settings.current()
    if not cfg.upi_id:
        raise AppError(409, "UPI_NOT_CONFIGURED", "Payments are not set up yet. Ask the administrator to add the UPI ID in Settings.")
    total = sum((p.amount for _, p in priced), Decimal(0))
    amount = f"{total:.2f}"
    note = f"REG{emp.id}T" + "-".join(str(t.term_number) for t, _ in priced)
    uri = upi_uri(cfg.upi_id, cfg.payee_name, amount, note)
    return {"upi_id": cfg.upi_id, "payee_name": cfg.payee_name or cfg.upi_id, "amount": amount, "note": note,
            "items": [{"employee_term_id": t.id, "term_number": t.term_number, "plan_code": p.code,
                       "plan_label": plans.label(p.code), "amount": f"{p.amount:.2f}"} for t, p in priced],
            "upi_uri": uri, "qr": qr.encode_rows(uri)}


@router.get("/api/employees/{employee_id}/payment-qr")
def payment_qr(employee_id: int, terms: list[int] = Query(default=[]), db: Session = Depends(get_db),
               user: User = Depends(current_user)) -> dict:
    """QR for the total of the given terms (default: every term still to be paid)."""
    return _qr(get_employee_or_404(db, user, employee_id), terms, user)


@router.get("/api/employees/{employee_id}/terms/{term_id}/payment-qr")
def term_payment_qr(employee_id: int, term_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    return _qr(get_employee_or_404(db, user, employee_id), [term_id], user)


@router.get("/api/employees/{employee_id}/payments")
def employee_payments(employee_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    emp = get_employee_or_404(db, user, employee_id)
    rows = db.execute(
        select(EmployeePayment).where(EmployeePayment.employee_id == emp.id).order_by(EmployeePayment.id.desc())
    ).unique().scalars()
    return [_out(r) for r in rows]


def _submit(db: Session, request: Request, user: User, emp: Employee, body: PaymentCreate) -> dict:
    is_admin = user.role == Role.ADMIN
    terms = _terms_to_pay(emp, body.term_ids, is_admin)
    if body.plan_code is not None:
        if not is_admin or len(terms) != 1:
            raise AppError(422, "VALIDATION_ERROR", "Change a term's plan on the term itself.")
        terms[0].plan_code = _plan_or_422(body.plan_code).code
    priced = _priced(terms)
    utr = re.sub(r"[\s-]", "", body.utr_number or "").upper() or None
    if utr is None and not is_admin:
        raise AppError(422, "VALIDATION_ERROR", "Enter the UTR number.", [{"field": "utr_number", "message": "Enter the UTR number."}])
    if utr is not None and not UTR_RE.match(utr):
        msg = "Enter the 12-digit UPI reference (UTR) number shown in your payment app."
        raise AppError(422, "VALIDATION_ERROR", msg, [{"field": "utr_number", "message": msg}])
    if utr is not None and db.execute(select(EmployeePayment.id).where(EmployeePayment.utr_number == utr)).first():
        msg = "This UTR number has already been submitted."
        raise AppError(409, "UTR_USED", msg, [{"field": "utr_number", "message": msg}])

    total = sum((p.amount for _, p in priced), Decimal(0))
    pay = EmployeePayment(employee_id=emp.id, amount=total, utr_number=utr, submitted_by=user.id, status=plans.PENDING,
                          items=[EmployeePaymentItem(employee_term_id=t.id, plan_code=p.code, amount=p.amount) for t, p in priced])
    if is_admin:  # an administrator recording a payment has verified it already
        pay.status, pay.reviewed_by, pay.reviewed_at, pay.admin_note = plans.APPROVED, user.id, datetime.now(UTC), body.note
    for t, _ in priced:
        t.payment_status = plans.APPROVED if is_admin else plans.PENDING
    db.add(pay)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "UTR_USED", "This UTR number has already been submitted.") from exc
    label = pay.plan_label
    audit.log(db, request, user, "PAYMENT_RECORDED" if is_admin else "PAYMENT_SUBMITTED", "employee_payment", pay.id,
              new={"employee_id": emp.id, "terms": [t.term_number for t, _ in priced],
                   "plans": [p.code for _, p in priced], "amount": str(total), "utr": utr})
    # The plan's documents go to the administrator together with the payment; rejecting the payment withdraws them.
    requested = _raise_plan_requests(db, request, pay)
    events.payment_submitted(db, emp, user, label, utr, total, requested)
    if is_admin:
        events.payment_reviewed(db, emp, user, True, label, body.note, total, recorded=True)
    db.commit()
    db.refresh(pay)
    db.refresh(emp)
    return {"payment": _out(pay), "employee": EmployeeDetail.model_validate(emp).model_dump(mode="json"),
            "requests_created": requested}


@router.post("/api/employees/{employee_id}/payments", status_code=201)
def submit_payment(employee_id: int, body: PaymentCreate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(current_user)) -> dict:
    """One UTR for the given terms (default: every term still to be paid)."""
    return _submit(db, request, user, get_employee_or_404(db, user, employee_id), body)


@router.post("/api/employees/{employee_id}/terms/{term_id}/payments", status_code=201)
def submit_term_payment(employee_id: int, term_id: int, body: PaymentCreate, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(current_user)) -> dict:
    return _submit(db, request, user, get_employee_or_404(db, user, employee_id), body.model_copy(update={"term_ids": [term_id]}))


@router.get("/api/payments")
def list_payments(
    status: str | None = None, q: str | None = None, page: PageParams = Depends(),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    """All payments for an administrator; a consultancy or user sees the payments of its own employees (payment history).

    ``status_counts`` gives how many payments each status tab holds (same scope and search, any status), so every tab
    can show its count, not only the open one.
    """
    stmt = select(EmployeePayment).join(Employee, Employee.id == EmployeePayment.employee_id).order_by(EmployeePayment.id.desc())
    owner = employee_owner_filter(db, user)
    if owner is not None:
        stmt = stmt.where(owner)
    if q:
        stmt = stmt.where(Employee.full_name.ilike(f"%{q}%") | EmployeePayment.utr_number.ilike(f"%{q.strip().upper()}%"))
    by_status = dict(db.execute(
        stmt.order_by(None).with_only_columns(EmployeePayment.status, func.count()).group_by(EmployeePayment.status)
    ).all())
    counts = {s: by_status.get(s, 0) for s in (plans.PENDING, plans.APPROVED, plans.REJECTED)}
    if status:
        stmt = stmt.where(EmployeePayment.status == status)
    return {**paginate(db, stmt, page, PaymentOut), "status_counts": {"ALL": sum(by_status.values()), **counts}}


def _review(db: Session, request: Request, admin: User, payment_id: int, approve: bool, note: str | None) -> dict:
    pay = db.get(EmployeePayment, payment_id)
    if pay is None:
        raise AppError(404, "NOT_FOUND", "Payment not found.")
    if pay.status != plans.PENDING:
        raise AppError(409, "ALREADY_REVIEWED", f"This payment was already {pay.status.lower()}.")
    if not approve and not (note or "").strip():
        raise AppError(422, "VALIDATION_ERROR", "Give a reason so the payer knows what to fix.",
                       [{"field": "note", "message": "Give a reason."}])
    emp = pay.employee
    pay.status = plans.APPROVED if approve else plans.REJECTED
    pay.reviewed_by, pay.reviewed_at, pay.admin_note = admin.id, datetime.now(UTC), (note or "").strip() or None
    for item in pay.items:
        term = item.term
        if approve:
            term.payment_status, term.plan_code = plans.APPROVED, item.plan_code
        elif term.payment_status == plans.PENDING:
            term.payment_status = plans.REJECTED  # the payer can submit a new UTR for this term
    audit.log(db, request, admin, "PAYMENT_APPROVED" if approve else "PAYMENT_REJECTED", "employee_payment", pay.id,
              new={"employee_id": emp.id, "terms": pay.term_numbers, "utr": pay.utr_number, "note": pay.admin_note})
    # Approving also raises anything not requested yet (e.g. a template added since); rejecting withdraws the requests.
    requested = _raise_plan_requests(db, request, pay) if approve else 0
    cancelled = 0 if approve else _cancel_plan_requests(db, request, admin, pay)
    events.payment_reviewed(db, emp, admin, approve, pay.plan_label, pay.admin_note, pay.amount, cancelled)
    db.commit()
    db.refresh(pay)
    return {**_out(pay), "requests_created": requested, "requests_cancelled": cancelled}


@router.post("/api/payments/{payment_id}/approve")
def approve_payment(payment_id: int, body: PaymentReview, request: Request, db: Session = Depends(get_db),
                    admin: User = Depends(require_admin)) -> dict:
    return _review(db, request, admin, payment_id, True, body.note)


@router.post("/api/payments/{payment_id}/reject")
def reject_payment(payment_id: int, body: PaymentReview, request: Request, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)) -> dict:
    return _review(db, request, admin, payment_id, False, body.note)
