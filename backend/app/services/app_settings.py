"""Admin-editable application settings.

Only behavior that genuinely varies between organizations lives here, and every key is honoured by the server:

* ``documents.*``      how generated documents are formatted (date format, salary breakdown)
* ``payslips.holidays`` public holidays excluded from "days worked"
* ``requests.block_incomplete``  refuse requests whose employee/term data is still incomplete
* ``notifications.coalesce_minutes``  how long repeated edits are folded into one notification
* ``payments.upi_id`` / ``payments.payee_name``  where registration payments are paid (drawn as a UPI QR code)

Values are stored as JSON rows in ``app_settings``; anything not stored uses the default below. Reads go through
``current()``, a small per-process cache (refreshed after every save and at most ``TTL`` seconds old otherwise), so document
generation does not hit the database for settings on every call. If the table is missing (migration not yet run) the defaults apply.
"""
import re
import time
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import session_factory
from app.models import AppSetting

DATE_FORMATS: dict[str, str] = {
    "%d-%m-%Y": "DD-MM-YYYY",
    "%d/%m/%Y": "DD/MM/YYYY",
    "%Y-%m-%d": "YYYY-MM-DD",
    "%d %B %Y": "DD Month YYYY",
}

DEFAULTS: dict[str, Any] = {
    "documents.date_format": "%d-%m-%Y",
    "documents.salary_base_pct": 50,
    "documents.salary_hra_pct": 20,
    "documents.salary_other_pct": 30,
    "documents.net_monthly_deduction": 200,
    "payslips.holidays": ["01-26", "08-15", "10-02"],  # India: Republic Day, Independence Day, Gandhi Jayanti
    "requests.block_incomplete": False,
    "notifications.coalesce_minutes": 10,
    "payments.upi_id": "",
    "payments.payee_name": "",
}

MAX_HOLIDAYS = 60


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _pct(v: Any) -> float | int:
    if not _is_number(v) or not 0 <= v <= 100:
        raise ValueError("Enter a number between 0 and 100.")
    return v


def _deduction(v: Any) -> float | int:
    if not _is_number(v) or not 0 <= v <= 10_000_000:
        raise ValueError("Enter an amount of 0 or more.")
    return v


def _holidays(v: Any) -> list[str]:
    if not isinstance(v, list) or len(v) > MAX_HOLIDAYS:
        raise ValueError(f"Provide a list of at most {MAX_HOLIDAYS} dates.")
    out: set[str] = set()
    for item in v:
        if not isinstance(item, str) or len(item) != 5 or item[2] != "-" or not (item[:2] + item[3:]).isdigit():
            raise ValueError("Holidays must be written MM-DD.")
        try:
            date(2000, int(item[:2]), int(item[3:]))  # 2000 is a leap year, so 02-29 is accepted
        except ValueError as exc:
            raise ValueError(f"{item} is not a real date.") from exc
        out.add(item)
    return sorted(out)


def _bool(v: Any) -> bool:
    if not isinstance(v, bool):
        raise ValueError("Must be true or false.")
    return v


def _minutes(v: Any) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 1440:
        raise ValueError("Enter whole minutes between 0 and 1440 (0 turns collapsing off).")
    return v


_UPI_ID = re.compile(r"^[A-Za-z0-9._-]{2,256}@[A-Za-z][A-Za-z0-9.]{1,64}$")


def _upi_id(v: Any) -> str:
    if not isinstance(v, str):
        raise ValueError("Enter a UPI ID such as name@okaxis.")
    v = v.strip()
    if v and not _UPI_ID.match(v):
        raise ValueError("Enter a UPI ID such as name@okaxis.")
    return v


def _payee_name(v: Any) -> str:
    if not isinstance(v, str) or len(v.strip()) > 60:
        raise ValueError("Enter a name of at most 60 characters.")
    return v.strip()


def _date_format(v: Any) -> str:
    if v not in DATE_FORMATS:
        raise ValueError("Choose one of the offered formats.")
    return v


VALIDATORS = {
    "documents.date_format": _date_format,
    "documents.salary_base_pct": _pct,
    "documents.salary_hra_pct": _pct,
    "documents.salary_other_pct": _pct,
    "documents.net_monthly_deduction": _deduction,
    "payslips.holidays": _holidays,
    "requests.block_incomplete": _bool,
    "notifications.coalesce_minutes": _minutes,
    "payments.upi_id": _upi_id,
    "payments.payee_name": _payee_name,
}
assert set(VALIDATORS) == set(DEFAULTS)


def validate_update(values: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """Validate a partial update against ``base`` (the current values). Returns the cleaned changes.

    Raises 422 with per-key messages as ``details`` (``{"documents.date_format": "..."}``)."""
    errors: dict[str, str] = {}
    clean: dict[str, Any] = {}
    for key, raw in values.items():
        check = VALIDATORS.get(key)
        if check is None:
            errors[key] = "Unknown setting."
            continue
        try:
            clean[key] = check(raw)
        except ValueError as exc:
            errors[key] = str(exc)
    if not errors:
        merged = {**base, **clean}
        parts = [merged["documents.salary_base_pct"], merged["documents.salary_hra_pct"], merged["documents.salary_other_pct"]]
        if abs(sum(parts) - 100) > 0.01 and any(k.startswith("documents.salary_") and k.endswith("_pct") for k in clean):
            msg = f"Base, HRA and other must add up to 100% (currently {sum(parts):g}%)."
            errors.update({k: msg for k in ("documents.salary_base_pct", "documents.salary_hra_pct", "documents.salary_other_pct")})
    if errors:
        raise AppError(422, "INVALID_SETTINGS", "Some settings are not valid.", errors)
    return clean


def load_all(db: Session) -> dict[str, Any]:
    values = dict(DEFAULTS)
    for row in db.execute(select(AppSetting)).scalars():
        if row.key in DEFAULTS:  # ignore rows for settings that no longer exist
            values[row.key] = row.value
    return values


# ------------------------------------------------------------------ runtime view
@dataclass(frozen=True)
class AppConfig:
    date_format: str
    salary_base: float
    salary_hra: float
    salary_other: float
    net_deduction: float
    holidays: tuple[tuple[int, int], ...]  # (month, day)
    block_incomplete: bool
    coalesce_minutes: int
    upi_id: str = ""
    payee_name: str = ""


def to_config(values: dict[str, Any]) -> AppConfig:
    return AppConfig(
        date_format=values["documents.date_format"],
        salary_base=float(values["documents.salary_base_pct"]) / 100,
        salary_hra=float(values["documents.salary_hra_pct"]) / 100,
        salary_other=float(values["documents.salary_other_pct"]) / 100,
        net_deduction=float(values["documents.net_monthly_deduction"]),
        holidays=tuple((int(h[:2]), int(h[3:])) for h in values["payslips.holidays"]),
        block_incomplete=bool(values["requests.block_incomplete"]),
        coalesce_minutes=int(values["notifications.coalesce_minutes"]),
        upi_id=str(values["payments.upi_id"]),
        payee_name=str(values["payments.payee_name"]),
    )


TTL_SECONDS = 15.0
_cache: tuple[float, AppConfig] | None = None


def current() -> AppConfig:
    """The effective settings (cached per process; see module docstring)."""
    global _cache
    now = time.monotonic()
    if _cache is not None and now - _cache[0] < TTL_SECONDS:
        return _cache[1]
    try:
        with session_factory()() as db:
            values = load_all(db)
    except Exception:  # noqa: BLE001 - e.g. table not migrated yet: run on defaults instead of failing
        values = dict(DEFAULTS)
    cfg = to_config(values)
    _cache = (now, cfg)
    return cfg


def invalidate() -> None:
    global _cache
    _cache = None
