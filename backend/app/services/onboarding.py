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
    LetterRequest,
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


def _employee_steps(db: Session, user: User) -> list[dict[str, Any]]:
    emp = db.execute(select(Employee).where(Employee.user_id == user.id)).scalar_one_or_none()
    terms = list(emp.terms) if emp else []
    essentials = bool(emp and emp.email and emp.phone and emp.gender and emp.date_of_birth and emp.address)
    assigned = bool(emp and (emp.employee_code or any(t.employee_code for t in terms)) and any(t.company_id for t in terms))
    return [
        _item(
            "profile",
            "Complete your profile",
            "Add your email, phone, gender, date of birth and address." if emp else "Create your employee profile with your basic details.",
            essentials,
            "profile",
            "Open my profile",
        ),
        _item(
            "term",
            "Add your employment term",
            "Your role and joining date, so your documents show the right details.",
            any(t.joining_date for t in terms),
            "profile",
            "Add a term",
        ),
        _item(
            "assigned",
            "Employee ID and company assigned",
            "Your administrator assigns these. There is nothing for you to do here.",
            assigned,
            waiting=True,
        ),
        _item(
            "request",
            "Request your first document",
            "Choose the document and term, review the details, and submit.",
            _count(db, select(LetterRequest.id).where(LetterRequest.requested_by_user_id == user.id)) > 0,
            "requests/new",
            "Request a document",
        ),
        _item(
            "document",
            "Get your first document",
            "Once an administrator approves and generates it, preview or download it here.",
            _count(db, scoped_letters(db, user).with_only_columns(Letter.id)) > 0,
            "letters",
            "Open my documents",
        ),
    ]


def _consultancy_steps(db: Session, user: User) -> list[dict[str, Any]]:
    c = db.execute(select(Consultancy).where(Consultancy.user_id == user.id)).scalar_one_or_none()
    cid = c.id if c else -1
    mine = select(Employee.id).where(Employee.consultancy_id == cid)
    terms = select(EmployeeTerm).where(EmployeeTerm.employee_id.in_(mine))
    return [
        _item(
            "contact",
            "Add your contact details",
            "So the administrator can reach you about requests and documents.",
            bool(c and c.contact_name and c.contact_email and c.contact_phone),
            "profile",
            "Open profile",
        ),
        _item(
            "employee",
            "Add your first employee",
            "Add the people you request documents for.",
            _count(db, mine) > 0,
            "employees",
            "Add an employee",
        ),
        _item(
            "term",
            "Add an employment term",
            "Open an employee and add the term (role and dates) you need documents for.",
            _count(db, terms.with_only_columns(EmployeeTerm.id)) > 0,
            "employees",
            "Open my employees",
        ),
        _item(
            "assigned",
            "Employee ID and company assigned",
            "The administrator assigns these. There is nothing for you to do here.",
            _count(
                db,
                terms.where(EmployeeTerm.company_id.is_not(None), EmployeeTerm.employee_code.is_not(None)).with_only_columns(
                    EmployeeTerm.id
                ),
            )
            > 0,
            waiting=True,
        ),
        _item(
            "request",
            "Submit your first request",
            "Pick one or more employees, documents and terms, review, and submit.",
            _count(db, select(LetterRequest.id).where(LetterRequest.requested_by_consultancy_id == cid)) > 0,
            "requests/new",
            "Request documents",
        ),
        _item(
            "document",
            "Receive your first document",
            "Approved documents are generated by the administrator and appear here.",
            _count(db, scoped_letters(db, user).with_only_columns(Letter.id)) > 0,
            "letters",
            "Open generated documents",
        ),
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
