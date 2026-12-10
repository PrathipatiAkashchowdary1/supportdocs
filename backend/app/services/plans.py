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
import time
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

DEFAULT_PLANS: tuple[Plan, ...] = tuple(
    Plan(code, name, category, Decimal(amount), frozenset(k for k, row in _GRID.items() if row[i] == "1"))
    for i, (code, name, category, amount) in enumerate(_PLAN_ROWS)
)
CODES: tuple[str, ...] = tuple(p.code for p in DEFAULT_PLANS)
NOTE = "Professional Tax, PF and TDS are charged extra, based on your salary."
MAX_AMOUNT = Decimal("1000000")

# Every letter type that some plan controls. Letter types outside this set are not limited by plans.
GATED_LETTER_TYPES: frozenset[str] = frozenset(t for f in FEATURES for t in f.letter_types)

# --- administrator edits -------------------------------------------------------------------------------------------------
# An administrator may change each plan's category, price and what it includes (Website -> Plans & pricing). The edits are
# stored as one JSON document in ``site_content`` under ``STORE_KEY`` and read through a small per-process cache, refreshed
# after every save and at most ``TTL_SECONDS`` old otherwise (the same rule as Settings). The seven plan codes are fixed.
STORE_KEY = "plans"
TTL_SECONDS = 15.0
_cache: tuple[float, tuple[Plan, ...]] | None = None


def _apply(doc: object) -> tuple[Plan, ...]:
    """The default plans with valid edits from ``doc`` applied; anything invalid is ignored, never fatal."""
    edits = {e.get("code"): e for e in (doc or {}).get("plans", []) if isinstance(e, dict)} if isinstance(doc, dict) else {}
    keys = {f.key for f in FEATURES}
    out = []
    for p in DEFAULT_PLANS:
        e = edits.get(p.code) or {}
        try:
            amount = Decimal(str(e["amount"])) if "amount" in e else p.amount
            if not (Decimal(0) <= amount <= MAX_AMOUNT):
                amount = p.amount
        except Exception:  # noqa: BLE001 - a bad stored value falls back to the default
            amount = p.amount
        category = e.get("category") if isinstance(e.get("category"), str) and e["category"].strip() else p.category
        feats = e.get("features")
        features = frozenset(f for f in feats if f in keys) if isinstance(feats, list) else p.features
        out.append(Plan(p.code, p.name, category.strip()[:40], amount, features))
    return tuple(out)


def current() -> tuple[Plan, ...]:
    """The plans in effect (cached per process)."""
    global _cache
    now = time.monotonic()
    if _cache is not None and now - _cache[0] < TTL_SECONDS:
        return _cache[1]
    try:
        from app.database.session import session_factory
        from app.models import SiteContent
        with session_factory()() as db:
            row = db.get(SiteContent, STORE_KEY)
            result = _apply(row.value if row else None)
    except Exception:  # noqa: BLE001 - e.g. no database yet: run on the defaults
        result = DEFAULT_PLANS
    _cache = (now, result)
    return result


def invalidate() -> None:
    global _cache
    _cache = None


def get(code: str | None) -> Plan | None:
    return next((p for p in current() if p.code == (code or "")), None)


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


def _plan_json(p: Plan) -> dict:
    return {"code": p.code, "name": p.name, "category": p.category, "amount": str(p.amount),
            "features": sorted(p.features), "letter_types": letter_types_for(p)}


def catalog(source: tuple[Plan, ...] | None = None) -> dict:
    return {
        "plans": [_plan_json(p) for p in (source if source is not None else current())],
        "features": [{"key": f.key, "label": f.label, "letter_types": list(f.letter_types)} for f in FEATURES],
        "gated_letter_types": sorted(GATED_LETTER_TYPES),
        "note": NOTE,
    }
