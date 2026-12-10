"""Letter requests raised by plans: every document in a term's plan goes to the administrator as a request.

Used when a payment is submitted (routers/payments.py) and when an administrator moves a paid term to another plan
(routers/employees.py). Letter types without an active template, and documents already requested for the term, are skipped.
"""
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Employee, EmployeeTerm, LetterRequest, LetterTemplate, RequestStatus, User
from app.services import audit, plans, workflow
from app.services.numbering import next_number

CLOSED = (RequestStatus.REJECTED, RequestStatus.CANCELLED)


def raise_for_term(db: Session, http: Request, actor: User, emp: Employee, term: EmployeeTerm, plan_code: str,
                   batch_id: str, note: str, extra: dict | None = None) -> int:
    """Request every document of ``plan_code`` for ``term`` on behalf of ``actor``; returns how many were created."""
    plan = plans.get(plan_code)
    if plan is None:
        return 0
    available = set(db.execute(select(LetterTemplate.letter_type).where(LetterTemplate.is_active.is_(True))).scalars())
    taken = set(db.execute(select(LetterRequest.letter_type).where(
        LetterRequest.employee_term_id == term.id, LetterRequest.status.not_in(CLOSED))).scalars())
    created = 0
    for letter_type in plans.letter_types_for(plan):
        if letter_type not in available or letter_type in taken:
            continue
        req = LetterRequest(
            request_number=next_number(db, "REQ"), employee_id=emp.id, employee_term_id=term.id,
            requested_by_user_id=actor.id, requested_by_consultancy_id=emp.consultancy_id,
            letter_type=letter_type, status=RequestStatus.PENDING_ADMIN, batch_id=batch_id,
        )
        db.add(req)
        db.flush()
        workflow.record(db, req, RequestStatus.PENDING_ADMIN, actor, note, initial=True)
        audit.log(db, http, actor, "LETTER_REQUESTED", "letter_request", req.id,
                  new={"request_number": req.request_number, "employee_id": emp.id, "term": term.term_number,
                       "letter_type": letter_type, "batch_id": batch_id, **(extra or {})})
        created += 1
    return created
