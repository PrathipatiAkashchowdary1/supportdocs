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
    Feature("experience", "Experience letter", ("Experience Letter",)),
    Feature("certificate", "Internship certificate", ("Internship Certificate",)),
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
    "certificate":        "1111111",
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
NOTE = "Professional Tax, PF and TDS are charged extra, based on your salary."
MAX_AMOUNT = Decimal("1000000")
MAX_PLANS = 20
MAX_CUSTOM_FEATURES = 30
BUILTIN_KEYS: frozenset[str] = frozenset(f.key for f in FEATURES)


@dataclass(frozen=True)
class Catalog:
    plans: tuple[Plan, ...]
    features: tuple[Feature, ...]  # the built-in ones first, then the ones an administrator added


DEFAULT_CATALOG = Catalog(DEFAULT_PLANS, FEATURES)

# --- administrator edits -------------------------------------------------------------------------------------------------
# An administrator edits the plans (name, price, what each includes), adds plans and adds "Included" items (Website ->
# Plans & contact). Everything is stored as one JSON document in ``site_content`` under ``STORE_KEY``:
#     {"plans": [{"code", "name", "category", "amount", "features"}], "features": [{"key", "label", "letter_types"}]}
# where "features" holds only the added items (the built-in ones always exist). It is read through a small per-process
# cache, refreshed after every save and at most ``TTL_SECONDS`` old otherwise (the same rule as Settings). Anything invalid
# in the stored document is skipped, never fatal; with no usable plans the defaults apply.
STORE_KEY = "plans"
STORE_VERSION = 2  # 2: "Experience letter / certificate" became "Experience letter" + "Internship certificate"
TTL_SECONDS = 15.0
_cache: tuple[float, Catalog] | None = None


def _text(v: object, limit: int) -> str:
    return v.strip()[:limit] if isinstance(v, str) else ""


def _apply(doc: object) -> Catalog:
    if not isinstance(doc, dict):
        return DEFAULT_CATALOG
    features = list(FEATURES)
    for e in doc.get("features") or []:
        if not isinstance(e, dict):
            continue
        key, label_ = _text(e.get("key"), 40), _text(e.get("label"), 60)
        types = tuple(t for t in (_text(x, 100) for x in (e.get("letter_types") or []) if isinstance(x, str)) if t)
        if key and label_ and key not in {f.key for f in features}:
            features.append(Feature(key, label_, types))
    keys = {f.key for f in features}
    defaults = {p.code: p for p in DEFAULT_PLANS}
    plans_: list[Plan] = []
    for e in doc.get("plans") or []:
        if not isinstance(e, dict):
            continue
        code = _text(e.get("code"), 20)
        if not code or code in {p.code for p in plans_}:
            continue
        base = defaults.get(code)
        try:
            amount = Decimal(str(e["amount"]))
            if not (Decimal(0) <= amount <= MAX_AMOUNT):
                raise ValueError
        except Exception:  # noqa: BLE001 - a bad stored value falls back to the default (or skips a new plan)
            if base is None:
                continue
            amount = base.amount
        name = _text(e.get("name"), 40) or (base.name if base else code.replace("PLAN_", "Plan "))
        category = _text(e.get("category"), 40) or (base.category if base else name)
        feats = e.get("features")
        if isinstance(feats, list) and doc.get("version", 1) < 2 and "experience" in feats:
            feats = [*feats, "certificate"]  # saved before the split: the old item covered both documents
        chosen = frozenset(f for f in feats if f in keys) if isinstance(feats, list) else (base.features if base else frozenset())
        plans_.append(Plan(code, name, category, amount, chosen))
    return Catalog(tuple(plans_) or DEFAULT_PLANS, tuple(features))


def current_catalog() -> Catalog:
    """The plans and included items in effect (cached per process)."""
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
        result = DEFAULT_CATALOG
    _cache = (now, result)
    return result


def current() -> tuple[Plan, ...]:
    return current_catalog().plans


def invalidate() -> None:
    global _cache
    _cache = None


def gated_letter_types(cat: Catalog | None = None) -> frozenset[str]:
    """Every letter type some included item controls. Letter types outside this set are not limited by plans."""
    return frozenset(t for f in (cat or current_catalog()).features for t in f.letter_types)


def get(code: str | None) -> Plan | None:
    return next((p for p in current() if p.code == (code or "")), None)


def label(code: str | None) -> str:
    p = get(code)
    return f"{p.name} · {p.category}" if p else (code or "No plan")


def letter_types_for(plan: Plan, cat: Catalog | None = None) -> list[str]:
    return sorted({t for f in (cat or current_catalog()).features if f.key in plan.features for t in f.letter_types})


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
    if letter_type in gated_letter_types() and (plan is None or letter_type not in letter_types_for(plan)):
        name = f"{plan.name} ({plan.category})" if plan else "the current plan"
        return "NOT_IN_PLAN", f"{letter_type} is not included in {name}, the plan for this term."
    return None


def _plan_json(p: Plan, cat: Catalog) -> dict:
    return {"code": p.code, "name": p.name, "category": p.category, "amount": str(p.amount),
            "features": sorted(p.features), "letter_types": letter_types_for(p, cat)}


def catalog(cat: Catalog | None = None) -> dict:
    cat = cat or current_catalog()
    return {
        "plans": [_plan_json(p, cat) for p in cat.plans],
        "features": [{"key": f.key, "label": f.label, "letter_types": list(f.letter_types), "builtin": f.key in BUILTIN_KEYS}
                     for f in cat.features],
        "gated_letter_types": sorted(gated_letter_types(cat)),
        "note": NOTE,
    }
