"""Registration plans (from Plans.xlsx) and which documents each plan unlocks.

An employee registers in five steps: details -> term 1 -> plan -> UPI payment -> UTR number. An administrator then checks the
UTR against the bank and approves or rejects it. Only an approved plan unlocks letter requests, and only for the letter types
the plan includes.

Payment status of an employee:

* ``UNPAID``    registered but no payment submitted yet
* ``PENDING``   UTR submitted, waiting for an administrator to verify it
* ``APPROVED``  verified; letter requests are limited to the plan's documents
* ``REJECTED``  the UTR could not be verified; the employee must pay / submit again
* ``EXEMPT``    employees that existed before plans were introduced: no plan limits apply
"""
from dataclasses import dataclass
from decimal import Decimal

UNPAID, PENDING, APPROVED, REJECTED, EXEMPT = "UNPAID", "PENDING", "APPROVED", "REJECTED", "EXEMPT"
PAYMENT_STATUSES = (UNPAID, PENDING, APPROVED, REJECTED, EXEMPT)


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    letter_types: tuple[str, ...]  # system letter types this feature unlocks (empty = a service, not a letter)


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    category: str
    amount: Decimal
    features: frozenset[str]


FEATURES: tuple[Feature, ...] = (
    Feature("offer", "Offer letter", ("Offer Letter", "Internship Offer Letter")),
    Feature("appointment", "Appointment letter", ("Appointment Letter",)),
    Feature("experience", "Experience letter / certificate", ("Experience Letter", "Internship Certificate")),
    Feature("relieving", "Relieving letter", ("Relieving Letter",)),
    Feature("payslips", "Payslips", ("Payslip",)),
    Feature("hike", "Hike letter", ("Hike Letter",)),
    Feature("lor", "Letter of recommendation", ("Recommendation Letter",)),
    Feature("leave", "Leave letter", ("Leave Letter",)),
    Feature("salary_certificate", "Salary certificate", ("Salary Certificate",)),
    Feature("bank_statement", "Bank statement", ("Bank Statement",)),
    Feature("form16", "Form-16", ("Form-16",)),
    Feature("esi_pf", "ESI & PF", ("ESI & PF",)),
    Feature("website_verify", "Website verification", ()),
    Feature("email", "Email verification", ()),
    Feature("mobile", "Mobile verification", ()),
    Feature("physical", "Physical verification", ()),
)

# The ✓ / × grid of Plans.xlsx: one string per feature, one character per plan (Plan-1 .. Plan-7).
_GRID = {
    "offer":              "0111111",
    "appointment":        "0001111",
    "experience":         "1111111",
    "relieving":          "0001111",
    "payslips":           "0011111",
    "hike":               "0001111",
    "lor":                "0001111",
    "leave":              "0001111",
    "salary_certificate": "0000011",
    "bank_statement":     "0010011",
    "form16":             "0010011",
    "esi_pf":             "0000001",
    "website_verify":     "1111111",
    "email":              "0111111",
    "mobile":             "0111111",
    "physical":           "0000011",
}
assert set(_GRID) == {f.key for f in FEATURES}

_PLAN_ROWS = (
    ("PLAN_1", "Plan 1", "Course", "1000"),
    ("PLAN_2", "Plan 2", "Internship", "2000"),
    ("PLAN_3", "Plan 3", "Internship+", "3000"),
    ("PLAN_4", "Plan 4", "Non-MCA", "3000"),
    ("PLAN_5", "Plan 5", "MCA-Gen", "7000"),
    ("PLAN_6", "Plan 6", "MCA-Gen+", "15000"),
    ("PLAN_7", "Plan 7", "MCA-Gen++", "30000"),
)

PLANS: tuple[Plan, ...] = tuple(
    Plan(code, name, category, Decimal(amount), frozenset(k for k, row in _GRID.items() if row[i] == "1"))
    for i, (code, name, category, amount) in enumerate(_PLAN_ROWS)
)
BY_CODE = {p.code: p for p in PLANS}
NOTE = "Professional Tax, PF and TDS are charged extra, based on your salary."

# Every letter type that some plan controls. Letter types outside this set are not limited by plans.
GATED_LETTER_TYPES: frozenset[str] = frozenset(t for f in FEATURES for t in f.letter_types)


def get(code: str | None) -> Plan | None:
    return BY_CODE.get(code or "")


def label(code: str | None) -> str:
    p = get(code)
    return f"{p.name} · {p.category}" if p else (code or "No plan")


def letter_types_for(plan: Plan) -> list[str]:
    return sorted(t for f in FEATURES if f.key in plan.features for t in f.letter_types)


def allowed_letter_types(plan_code: str | None, payment_status: str) -> list[str] | None:
    """Gated letter types that may be requested for a term; ``None`` means no plan limit (exempt)."""
    if payment_status == EXEMPT:
        return None
    plan = get(plan_code)
    if payment_status != APPROVED or plan is None:
        return []
    return letter_types_for(plan)


def check_request(plan_code: str | None, payment_status: str, letter_type: str) -> tuple[str, str] | None:
    """Why a term may not get ``letter_type`` as (code, message), or None when it is allowed."""
    if payment_status == EXEMPT:
        return None
    if payment_status != APPROVED:
        if payment_status == PENDING:
            return "PAYMENT_PENDING", "The payment for this term is waiting for verification by an administrator."
        return "PAYMENT_REQUIRED", "Choose a plan for this term and complete its payment before requesting documents."
    plan = get(plan_code)
    if letter_type in GATED_LETTER_TYPES and (plan is None or letter_type not in letter_types_for(plan)):
        name = f"{plan.name} ({plan.category})" if plan else "the current plan"
        return "NOT_IN_PLAN", f"{letter_type} is not included in {name}, the plan for this term."
    return None


def catalog() -> dict:
    return {
        "plans": [
            {"code": p.code, "name": p.name, "category": p.category, "amount": str(p.amount),
             "features": sorted(p.features), "letter_types": letter_types_for(p)}
            for p in PLANS
        ],
        "features": [{"key": f.key, "label": f.label, "letter_types": list(f.letter_types)} for f in FEATURES],
        "gated_letter_types": sorted(GATED_LETTER_TYPES),
        "note": NOTE,
    }
