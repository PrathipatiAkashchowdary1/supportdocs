"""Employee IDs assigned automatically.

Consultancies and users never enter an Employee ID, so the server gives a term one as soon as it has a company (and again,
as a safety net, when a document is generated). The format matches the admin term form: company prefix + YYMM + 4 digits,
e.g. ``CS26120427``. An ID typed by an administrator is never replaced.
"""
import secrets
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Company, Employee, EmployeeTerm

# Same prefixes as the admin form (frontend/src/components/employee.tsx); other companies use their first letters.
PREFIXES = {
    "Charvith Software": "CS",
    "CSA Software Pvt Ltd": "CSA",
    "Dinam Technologies": "DIL",
    "GYSBOX Teamworks": "GYS",
    "Janathaa Medial Services": "JMS",
    "Khushvika Services": "KS",
    "Seaone Software": "SO",
    "VividOne": "VI",
}


def prefix(company_name: str) -> str:
    return PREFIXES.get(company_name) or "".join(ch for ch in company_name if ch.isalnum())[:3].upper() or "EMP"


def _taken(db: Session, code: str) -> bool:
    return bool(db.scalar(select(EmployeeTerm.id).where(EmployeeTerm.employee_code == code).limit(1))
                or db.scalar(select(Employee.id).where(Employee.employee_code == code).limit(1)))


def new_code(db: Session, company: Company, today: date | None = None) -> str:
    d = today or date.today()
    head = f"{prefix(company.name)}{d:%y%m}"
    for _ in range(50):
        code = f"{head}{secrets.randbelow(10000):04d}"
        if not _taken(db, code):
            return code
    return f"{head}{secrets.randbelow(10**8):08d}"  # practically never reached


def ensure(db: Session, emp: Employee, term: EmployeeTerm, company: Company | None) -> str | None:
    """Give ``term`` an Employee ID if neither it nor the employee has one and a company is known. Returns the new ID, if any."""
    if company is None or term.employee_code or emp.employee_code:
        return None
    term.employee_code = new_code(db, company)
    return term.employee_code
