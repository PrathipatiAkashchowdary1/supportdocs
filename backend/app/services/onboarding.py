"""Getting-started checklist, computed from what actually exists in the system.

Nothing here is stored: each item is "done" because the data shows it is (a profile is filled in, a request exists, a template is uploaded),
so the checklist cannot disagree with reality and completes by itself as people use the app. Items marked ``waiting`` are steps only an
administrator can complete (they are shown, but the person cannot act on them). Items marked ``optional`` do not count towards progress.

``link`` is relative to the person's portal (``/admin``, ``/consultancy`` or ``/user``).
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AppSetting,
    Company,
    Consultancy,
    Employee,
    EmployeeTerm,
    Letter,
    LetterTemplate,
    RequestStatus,
    RequestStatusHistory,
    Role,
    User,
)
from app.services.access import scoped_letters


def _item(
    cid: str,
    title: str,
    description: str,
    done: bool,
    link: str | None = None,
    cta: str | None = None,
    optional: bool = False,
    waiting: bool = False,
) -> dict[str, Any]:
    return {
        "id": cid,
        "title": title,
        "description": description,
        "done": bool(done),
        "link": link,
        "cta": cta,
        "optional": optional,
        "waiting": waiting,
    }


def _count(db: Session, stmt: Any) -> int:
    return db.scalar(select(func.count()).select_from(stmt.subquery())) or 0


PAID = ("PENDING", "APPROVED", "EXEMPT")  # a UTR was submitted (or no payment is needed)
ACTIVE = ("APPROVED", "EXEMPT")  # the plan is active


def _employee_steps(db: Session, user: User) -> list[dict[str, Any]]:
    """Register (details) -> plan and UPI payment -> payment verified -> documents (requested automatically with the payment)."""
    emp = db.execute(select(Employee).where(Employee.user_id == user.id)).scalar_one_or_none()
    terms = list(emp.terms) if emp else []
    essentials = bool(emp and emp.email and emp.phone and emp.gender and emp.date_of_birth and emp.address)
    return [
        _item("register", "Register your details", "Your name, contact details and the country you are going to.",
              emp is not None, "register", "Start registration"),
        _item("pay", "Choose a plan and pay", "Add your term with a plan, pay by UPI and submit the UTR. Your plan’s documents are "
              "requested automatically.", any(t.payment_status in PAID for t in terms), "register", "Choose plan & pay"),
        _item("verified", "Payment verified", "The administrator checks your UTR. Follow it under Payment history.",
              any(t.payment_status in ACTIVE for t in terms), waiting=True),
        _item("document", "Get your first document", "Once the administrator generates it, preview or download it under My documents.",
              _count(db, scoped_letters(db, user).with_only_columns(Letter.id)) > 0, "letters", "Open my documents"),
        _item("profile", "Complete your details", "Email, phone, gender, date of birth and address help the documents come out right.",
              essentials, "profile", "Open my profile", optional=True),
    ]


def _consultancy_steps(db: Session, user: User) -> list[dict[str, Any]]:
    """Contact details -> register an employee -> plans and UPI payment -> payment verified -> first document."""
    c = db.execute(select(Consultancy).where(Consultancy.user_id == user.id)).scalar_one_or_none()
    cid = c.id if c else -1
    mine = select(Employee.id).where(Employee.consultancy_id == cid)
    terms = select(EmployeeTerm.id).where(EmployeeTerm.employee_id.in_(mine))
    return [
        _item("contact", "Add your contact details", "So the administrator can reach you about payments and documents.",
              bool(c and c.contact_name and c.contact_email and c.contact_phone), "profile", "Open profile"),
        _item("register", "Register your first employee", "Their personal details and the country they are going to.",
              _count(db, mine) > 0, "employees/register", "Register employee"),
        _item("pay", "Choose plans and pay", "Add the employee’s terms with a plan each, pay by UPI and submit the UTR. The plan’s "
              "documents are requested automatically.",
              _count(db, terms.where(EmployeeTerm.payment_status.in_(PAID))) > 0, "employees", "Open my employees"),
        _item("verified", "Payment verified", "The administrator checks the UTR. Follow it under Payment history.",
              _count(db, terms.where(EmployeeTerm.payment_status.in_(ACTIVE))) > 0, waiting=True),
        _item("document", "Receive your first document", "It appears on the employee’s Generated documents tab, ready to preview "
              "or download.", _count(db, scoped_letters(db, user).with_only_columns(Letter.id)) > 0, "employees", "Open my employees"),
    ]


def _admin_steps(db: Session) -> list[dict[str, Any]]:
    reviewed = select(RequestStatusHistory.id).where(
        RequestStatusHistory.to_status.in_([RequestStatus.APPROVED.value, RequestStatus.REJECTED.value])
    )
    return [
        _item(
            "companies",
            "Set up your companies",
            "Each company has its own letterhead templates and Employee ID prefix.",
            _count(db, select(Company.id).where(Company.is_active.is_(True))) > 0,
            "companies",
            "Open companies",
        ),
        _item(
            "templates",
            "Upload your templates",
            "Upload DOCX templates with {{placeholders}} and check them with the preview.",
            _count(db, select(LetterTemplate.id).where(LetterTemplate.is_active.is_(True))) > 0,
            "templates",
            "Open templates",
        ),
        _item(
            "accounts",
            "Create accounts for your people",
            "Create employee logins here, and consultancies under Consultancies.",
            _count(db, select(User.id).where(User.role != Role.ADMIN)) > 0,
            "users",
            "Open users",
        ),
        _item(
            "settings",
            "Check the settings fit you",
            "Date format, salary split and payslip holidays. The defaults suit most organizations.",
            _count(db, select(AppSetting.key)) > 0,
            "settings",
            "Open settings",
            optional=True,
        ),
        _item(
            "review",
            "Review your first request",
            "Approve or reject it. Only approved requests can become documents.",
            _count(db, reviewed) > 0,
            "requests",
            "Open requests",
        ),
        _item(
            "document",
            "Generate your first document",
            "From an approved request, with one click once the checklist shows it is ready.",
            _count(db, select(Letter.id)) > 0,
            "requests",
            "Open requests",
        ),
    ]


def checklist(db: Session, user: User) -> list[dict[str, Any]]:
    if user.role == Role.ADMIN:
        return _admin_steps(db)
    if user.role == Role.CONSULTANCY:
        return _consultancy_steps(db, user)
    return _employee_steps(db, user)


def state(db: Session, user: User) -> dict[str, Any]:
    items = checklist(db, user)
    counted = [i for i in items if not i["optional"]]
    return {
        "tour_done": user.tour_completed_at is not None,
        "checklist_dismissed": user.checklist_dismissed_at is not None,
        "checklist": items,
        "progress": {"done": sum(1 for i in counted if i["done"]), "total": len(counted)},
    }
