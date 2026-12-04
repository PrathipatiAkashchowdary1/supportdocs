"""Builds the placeholder context from DB records and validates required fields.

All values come from the database (employee + term + company + letter) and admin-supplied
request parameters limited to ``ALLOWED_PARAMS`` — never from arbitrary frontend employee data.
"""
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from app.models import Company, Employee, EmployeeTerm
from app.services import app_settings

# Legacy placeholder names used by the existing templates -> canonical names.
ALIASES: dict[str, str] = {
    "name": "employee_name",
    "role": "designation",
    "emp_id": "employee_code",
    "date": "letter_date",
    "from_date": "joining_date",
    "to_date": "leaving_date",
    "join_date": "joining_date",
    "year": "years_worked",
    "month": "duration_months",
    "gross": "total_monthly",
    "net_pay": "net_monthly",
    "date_salary": "salary_effective_date",
}

# Per-request values an admin may set (e.g. payslip month, resignation date).
ALLOWED_PARAMS = {
    "month_year", "days_worked", "total_days", "salary_effective_date", "years_worked",
    "duration_months", "resignation_date", "revised_salary",
}

# Fields the system always fills at generation time.
SYSTEM_FIELDS = {"letter_number"}


def canonical(name: str) -> str:
    key = name.strip().lower()
    return ALIASES.get(key, key)


def _fmt_date(d: date | None) -> str | None:
    return d.strftime(app_settings.current().date_format) if d else None


def _money(x: Decimal | float) -> str:
    return f"{float(x):.2f}"


def _years_between(start: date | None, end: date | None) -> str | None:
    if not start or not end or end < start:
        return None
    years = (end - start).days / 365.25
    return str(max(1, round(years)))


def build_context(
    employee: Employee,
    term: EmployeeTerm,
    company: Company,
    letter_date: date | None,
    letter_number: str | None,
    params: Mapping[str, Any] | None = None,
) -> dict[str, str | None]:
    """Return canonical-name -> string value (None/"" means unresolved)."""
    ctx: dict[str, str | None] = {
        "employee_name": employee.full_name,
        "employee_email": employee.email,
        "employee_phone": employee.phone,
        "gender": employee.gender,
        "date_of_birth": _fmt_date(employee.date_of_birth),
        "employee_address": employee.address,
        "employee_code": term.employee_code or employee.employee_code,
        "designation": term.designation or employee.designation,
        "department": term.department or employee.department,
        "employment_type": term.employment_type,
        "joining_date": _fmt_date(term.joining_date),
        "leaving_date": _fmt_date(term.leaving_date),
        "company_name": company.name,
        "company_legal_name": company.legal_name or company.name,
        "company_address": ", ".join(
            p for p in (company.address, company.city, company.state, company.country, company.postal_code) if p
        ) or None,
        "letter_date": _fmt_date(letter_date),
        "letter_number": letter_number,
        "years_worked": _years_between(term.joining_date, term.leaving_date),
    }
    g = (employee.gender or "").strip().lower()
    ctx["gender_pronoun"] = {"male": "his", "female": "her"}.get(g)

    cfg = app_settings.current()

    def set_salary_context(salary: Decimal | float) -> None:
        s = float(salary)
        ctx["salary"] = _money(s)
        ctx["base_annum"], ctx["hra_annum"], ctx["other_annum"] = (
            _money(s * cfg.salary_base), _money(s * cfg.salary_hra), _money(s * cfg.salary_other),
        )
        ctx["base_monthly"], ctx["hra_monthly"], ctx["other_monthly"] = (
            _money(s * cfg.salary_base / 12), _money(s * cfg.salary_hra / 12), _money(s * cfg.salary_other / 12),
        )
        ctx["total_monthly"] = _money(s / 12)
        ctx["net_monthly"] = _money(s / 12 - cfg.net_deduction)

    # Salary breakdown: split and net deduction come from Settings (defaults: 50/20/30 and 200, as in the legacy app).
    if term.salary is not None:
        set_salary_context(term.salary)

    # Term-level extras, then request-level params (whitelisted) override.
    for k, v in (term.additional_data or {}).items():
        if v not in (None, ""):
            ctx[canonical(str(k))] = str(v)
    for k, v in (params or {}).items():
        if k in ALLOWED_PARAMS and v not in (None, ""):
            ctx[k] = str(v)
    revised_salary = (params or {}).get("revised_salary")
    if revised_salary not in (None, ""):
        set_salary_context(Decimal(str(revised_salary)))
    return ctx


_EMPLOYEE_FIELDS = {"employee_name", "employee_email", "employee_phone", "gender", "gender_pronoun", "date_of_birth", "employee_address"}
_TERM_FIELDS = {
    "designation", "department", "employment_type", "joining_date", "leaving_date", "years_worked", "salary", "base_annum",
    "hra_annum", "other_annum", "base_monthly", "hra_monthly", "other_monthly", "total_monthly", "net_monthly",
}


def field_category(field: str) -> str:
    """Who can fix a missing value: the employee profile, the employment term, or an administrator."""
    if field == "employee_code":
        return "admin"  # Employee ID is assigned by an administrator
    if field.startswith("company_"):
        return "admin"
    if field in _EMPLOYEE_FIELDS:
        return "employee"
    if field in _TERM_FIELDS:
        return "term"
    return "other"


def sample_records() -> tuple[Employee, EmployeeTerm, dict[str, str]]:
    """Transient (never persisted) records used to preview a template without touching real employee data."""
    emp = Employee(
        full_name="Priya Sharma", email="priya.sharma@example.com", phone="+91 98765 43210", gender="Female",
        date_of_birth=date(1996, 5, 14), address="12 Sample Street, Hyderabad", designation="Software Engineer",
        department="Engineering", employee_code="EMP-0001",
    )
    term = EmployeeTerm(
        term_number=1, employee_code="EMP-0001", designation="Software Engineer", department="Engineering",
        joining_date=date(2023, 4, 3), leaving_date=date(2025, 3, 31), employment_type="Full-time", salary=Decimal("600000"),
    )
    params = {
        "month_year": "Jan-2025", "days_worked": "22", "total_days": "31", "salary_effective_date": "01-04-2025",
        "resignation_date": "01-03-2025", "revised_salary": "720000", "duration_months": "6",
    }
    return emp, term, params


def standard_fields(company: Company) -> set[str]:
    """Canonical placeholder names the system can fill on its own (plus per-request / system values)."""
    emp, term, params = sample_records()
    ctx = build_context(emp, term, company, date.today(), "PREVIEW", params)
    return set(ctx) | ALLOWED_PARAMS | SYSTEM_FIELDS


def make_resolver(ctx: Mapping[str, str | None]):  # type: ignore[no-untyped-def]
    def resolve(raw_name: str) -> str | None:
        v = ctx.get(canonical(raw_name))
        return v if v not in (None, "") else None

    return resolve


def validate_fields(
    ctx: Mapping[str, str | None], required_fields: list[str], detected_placeholders: list[str]
) -> list[str]:
    """Return the sorted list of canonical field names that are required but unresolved."""
    needed = {canonical(f) for f in required_fields} | {canonical(p) for p in detected_placeholders}
    needed -= SYSTEM_FIELDS
    return sorted(f for f in needed if ctx.get(f) in (None, ""))
