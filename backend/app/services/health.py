"""Live health signals for the admin dashboard.

Every check answers one operational question ("can people get their documents?") and returns a status:

* ``ok``       nothing to do
* ``warn``     needs attention soon
* ``fail``     something is broken or overdue
* ``unknown``  cannot be judged here (e.g. no Alembic table in a dev database); never counts against the overall status

Thresholds are constants below so they are easy to find and change. PDF conversions are recorded in ``pdf_jobs`` (kind, outcome,
duration, error) so the dashboard can show a success rate and latency, not just "LibreOffice is installed".
"""

import json
import shutil
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, event, func, select, text
from sqlalchemy.orm import Session

from app.core.config import APP_VERSION, get_settings
from app.database.session import session_factory
from app.document_engine.pdf import PdfConversionError, _find_soffice
from app.models import (
    AuditLog,
    Letter,
    LetterRequest,
    LetterStatus,
    LetterTemplate,
    PdfJob,
    RequestStatus,
    Role,
    User,
)
from app.services import storage, workflow

PROCESS_STARTED = datetime.now(UTC)
BACKEND_DIR = Path(__file__).resolve().parents[2]

DB_SLOW_MS = 500
PDF_WINDOW = timedelta(hours=24)
PDF_FAIL_RATE_WARN = 0.10  # more than 10% of conversions failing (with at least PDF_MIN_RUNS runs)
PDF_MIN_RUNS = 3
PDF_CONSECUTIVE_FAIL = 3  # the latest N conversions all failed
PDF_SLOW_P95_MS = 60_000
DISK_WARN_FRACTION, DISK_FAIL_FRACTION = 0.15, 0.05
DISK_WARN_BYTES, DISK_FAIL_BYTES = 2 * 1024**3, 500 * 1024**2
BACKUP_WARN_HOURS, BACKUP_FAIL_HOURS = 26, 72  # a daily backup plus slack, then clearly overdue
REVIEW_WARN_HOURS, REVIEW_FAIL_HOURS = 48, 24 * 7  # oldest request still waiting for an admin
GENERATE_WARN_HOURS, GENERATE_FAIL_HOURS = 24, 72  # oldest approved request not yet generated
FAILED_SIGNIN_WARN, FAILED_SIGNIN_FAIL = 10, 50  # failed sign-ins in 24 hours
PENDING_ACCOUNT_DAYS = 7
TRUNCATED_PDF_BYTES = 65_535  # MySQL BLOB limit: see migration 0006
KEEP_PDF_JOBS = timedelta(days=30)

_REVIEWING = (
    RequestStatus.PENDING_ADMIN,
    RequestStatus.SUBMITTED,
    RequestStatus.ASSIGNED,
    RequestStatus.VALIDATING,
    RequestStatus.UNDER_REVIEW,
)
_last_prune = 0.0


# ------------------------------------------------------------------ recording PDF conversions
_QUEUE_KEY = "pdf_jobs"


def queue_pdf_job(db: Session, kind: str, ok: bool, ms: int, error: str | None) -> None:
    """Remember a conversion outcome; it is written once the session's transaction has ended.

    Writing straight away would wait on the request's own database locks (and be undone if the request fails, which is exactly
    when a failed conversion matters), so the write is deferred to ``_flush_pdf_jobs``."""
    db.info.setdefault(_QUEUE_KEY, []).append({"kind": kind, "ok": ok, "duration_ms": ms, "error": (error or "")[:500] or None})


@event.listens_for(Session, "after_transaction_end")
def _flush_pdf_jobs(session: Session, transaction: Any) -> None:
    if transaction.parent is not None or not session.info.get(_QUEUE_KEY):
        return
    jobs = session.info.pop(_QUEUE_KEY)
    global _last_prune
    try:
        with session_factory()() as own:
            own.add_all(PdfJob(**j) for j in jobs)
            if time.monotonic() - _last_prune > 3600:
                _last_prune = time.monotonic()
                own.execute(delete(PdfJob).where(PdfJob.created_at < datetime.now(UTC) - KEEP_PDF_JOBS))
            own.commit()
    except Exception:  # noqa: BLE001 - monitoring must never break document generation
        pass


# ------------------------------------------------------------------ helpers
def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _iso(dt: datetime | None) -> str | None:
    return _utc(dt).isoformat() if dt else None


def _hours_since(dt: datetime | None) -> float | None:
    return round((datetime.now(UTC) - _utc(dt)).total_seconds() / 3600, 1) if dt else None


def _pct(sorted_values: list[int], p: int) -> int | None:
    """Nearest-rank percentile of an already sorted list."""
    if not sorted_values:
        return None
    return sorted_values[max(0, min(len(sorted_values) - 1, -(-p * len(sorted_values) // 100) - 1))]


def _check(
    cid: str, group: str, label: str, status: str, headline: str, detail: str | None = None, link: str | None = None, **extra: Any
) -> dict[str, Any]:
    return {"id": cid, "group": group, "label": label, "status": status, "headline": headline, "detail": detail, "link": link, **extra}


# ------------------------------------------------------------------ checks
def _database(db: Session) -> dict[str, Any]:
    started = time.perf_counter()
    db.execute(text("select 1"))
    ms = round((time.perf_counter() - started) * 1000)
    status = "warn" if ms > DB_SLOW_MS else "ok"
    return _check("database", "platform", "Database", status, f"Responding in {ms} ms", f"{db.get_bind().dialect.name}", latency_ms=ms)


def _migrations(db: Session) -> dict[str, Any]:
    try:
        current = db.execute(text("select version_num from alembic_version")).scalar()
    except Exception:  # noqa: BLE001
        db.rollback()
        current = None
    head = None
    try:
        from alembic.config import Config  # noqa: PLC0415 - only needed for this check
        from alembic.script import ScriptDirectory  # noqa: PLC0415

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
    except Exception:  # noqa: BLE001
        head = None
    if current is None or head is None:
        return _check(
            "migrations",
            "platform",
            "Database schema",
            "unknown",
            "Version not tracked here",
            "No Alembic version table (or migration scripts) in this environment.",
            current=current,
            head=head,
        )
    if current != head:
        return _check(
            "migrations",
            "platform",
            "Database schema",
            "fail",
            f"Behind: at {current}, code expects {head}",
            "Run `alembic upgrade head` before using the new version.",
            current=current,
            head=head,
        )
    return _check("migrations", "platform", "Database schema", "ok", f"Up to date ({current})", current=current, head=head)


def _storage() -> dict[str, Any]:
    root = storage.storage_root()
    if not root.exists():
        # Created automatically on the first upload, so only a problem if it could not be created. (Template files that
        # are recorded but gone are caught by the template check.)
        try:
            import tempfile  # noqa: PLC0415

            with tempfile.NamedTemporaryFile(dir=root.parent):
                pass
        except OSError:
            return _check("storage", "platform", "File storage", "fail", "Folder is missing and cannot be created", str(root))
        return _check("storage", "platform", "File storage", "ok", "Not created yet", "It is created automatically on the first upload.")
    writable = True
    try:
        import tempfile  # noqa: PLC0415

        with tempfile.NamedTemporaryFile(dir=root):
            pass
    except OSError:
        writable = False
    usage = shutil.disk_usage(root)
    free_fraction = usage.free / usage.total if usage.total else 1
    if not writable or free_fraction < DISK_FAIL_FRACTION or usage.free < DISK_FAIL_BYTES:
        status, headline = "fail", "Not writable" if not writable else "Almost out of disk space"
    elif free_fraction < DISK_WARN_FRACTION or usage.free < DISK_WARN_BYTES:
        status, headline = "warn", "Disk space is getting low"
    else:
        status, headline = "ok", "Writable, plenty of space"
    return _check(
        "storage",
        "platform",
        "File storage",
        status,
        headline,
        f"{usage.free / 1024**3:.1f} GB free of {usage.total / 1024**3:.0f} GB",
        free_bytes=usage.free,
        total_bytes=usage.total,
        writable=writable,
    )


def _backups() -> dict[str, Any]:
    """Reads LATEST.json, which `python -m app.ops.backup create` writes after every attempt (success or failure)."""
    folder = get_settings().backup_dir
    if not folder:
        return _check(
            "backups",
            "platform",
            "Backups",
            "unknown",
            "Not monitored",
            "Set BACKUP_DIR and schedule the backup command so a failing backup is noticed. See docs/BACKUP_AND_RESTORE.md.",
        )
    latest = Path(folder) / "LATEST.json"
    if not latest.exists():
        return _check(
            "backups",
            "platform",
            "Backups",
            "warn",
            "No backup has run yet",
            f"Expected {latest}. Run the backup command once and schedule it.",
        )
    try:
        info = json.loads(latest.read_text(encoding="utf-8"))
        when = datetime.fromisoformat(info["created_at"])
    except (ValueError, KeyError, OSError):
        return _check("backups", "platform", "Backups", "fail", "Backup status file is unreadable", str(latest))
    age = _hours_since(when)
    if not info.get("ok"):
        return _check(
            "backups",
            "platform",
            "Backups",
            "fail",
            "The last backup failed",
            str(info.get("error") or "No error recorded"),
            at=_iso(when),
            age_hours=age,
        )
    status = "fail" if age is not None and age > BACKUP_FAIL_HOURS else "warn" if age is not None and age > BACKUP_WARN_HOURS else "ok"
    headline = f"Last backup {age:.0f} h ago" if age is not None and age >= 1 else "Last backup under an hour ago"
    detail = f"{info.get('name')} · {(info.get('bytes') or 0) / 1024 / 1024:.1f} MB · took {info.get('duration_seconds')} s"
    return _check("backups", "platform", "Backups", status, headline, detail, at=_iso(when), age_hours=age)


def _pdf(db: Session) -> dict[str, Any]:
    try:
        soffice = _find_soffice()
    except PdfConversionError as exc:
        return _check("pdf", "documents", "PDF converter", "fail", "LibreOffice not found", str(exc), "settings", runs=0, failures=0)
    rows = db.execute(
        select(PdfJob.ok, PdfJob.duration_ms, PdfJob.error, PdfJob.kind, PdfJob.created_at)
        .where(PdfJob.created_at >= datetime.now(UTC) - PDF_WINDOW)
        .order_by(PdfJob.id.desc())
    ).all()
    runs, failures = len(rows), sum(1 for r in rows if not r.ok)
    times = sorted(r.duration_ms for r in rows if r.ok)
    last = next((r for r in rows if not r.ok), None)
    streak = 0
    for r in rows:
        if r.ok:
            break
        streak += 1
    p95 = _pct(times, 95)
    if streak >= PDF_CONSECUTIVE_FAIL:
        status, headline = "fail", f"The last {streak} conversions failed"
    elif runs >= PDF_MIN_RUNS and failures / runs > PDF_FAIL_RATE_WARN:
        status, headline = "warn", f"{failures} of {runs} conversions failed in 24 h"
    elif p95 is not None and p95 > PDF_SLOW_P95_MS:
        status, headline = "warn", f"Slow: 95% finish within {p95 / 1000:.0f} s"
    elif runs == 0:
        status, headline = "ok", "Installed; no conversions in the last 24 h"
    else:
        status, headline = "ok", f"{runs - failures} of {runs} conversions succeeded in 24 h"
    return _check(
        "pdf",
        "documents",
        "PDF converter",
        status,
        headline,
        soffice,
        "settings",
        runs=runs,
        failures=failures,
        p50_ms=_pct(times, 50),
        p95_ms=p95,
        last_failure={"at": _iso(last.created_at), "error": last.error, "kind": last.kind} if last else None,
    )


def _templates(db: Session) -> dict[str, Any]:
    rows = db.execute(
        select(LetterTemplate.name, LetterTemplate.version, LetterTemplate.file_path).where(LetterTemplate.is_active.is_(True))
    ).all()
    missing = [f"{n} v{v}" for n, v, p in rows if not storage.safe_path(p).exists()]
    if missing:
        return _check(
            "templates",
            "documents",
            "Template files",
            "fail",
            f"{len(missing)} active template file{'s' if len(missing) != 1 else ''} missing",
            "Documents cannot be generated from: " + ", ".join(missing[:5]) + ("…" if len(missing) > 5 else ""),
            "templates",
            missing=missing,
        )
    return _check("templates", "documents", "Template files", "ok", f"All {len(rows)} active templates are on disk", link="templates")


def _documents(db: Session) -> dict[str, Any]:
    available = Letter.status == LetterStatus.AVAILABLE
    gone = db.scalar(select(func.count(Letter.id)).where(available, Letter.pdf_data.is_(None), Letter.file_path.is_(None))) or 0
    cut = db.scalar(select(func.count(Letter.id)).where(available, func.length(Letter.pdf_data) == TRUNCATED_PDF_BYTES)) or 0
    if gone:
        return _check(
            "documents",
            "documents",
            "Stored documents",
            "fail",
            f"{gone} document{'s' if gone != 1 else ''} have no PDF",
            "Regenerate them from the document page.",
            "letters",
            missing=gone,
            truncated=cut,
        )
    if cut:
        return _check(
            "documents",
            "documents",
            "Stored documents",
            "warn",
            f"{cut} PDF{'s' if cut != 1 else ''} may be cut off",
            f"Exactly {TRUNCATED_PDF_BYTES:,} bytes is the MySQL BLOB limit. Regenerate them.",
            "letters",
            missing=gone,
            truncated=cut,
        )
    return _check(
        "documents", "documents", "Stored documents", "ok", "Every available document has its PDF", link="letters", missing=0, truncated=0
    )


def _age_check(db: Session, cid: str, label: str, statuses: Any, column: Any, warn_h: int, fail_h: int, noun: str) -> dict[str, Any]:
    count = db.scalar(select(func.count(LetterRequest.id)).where(LetterRequest.status.in_(statuses))) or 0
    oldest = db.scalar(select(func.min(column)).where(LetterRequest.status.in_(statuses)))
    age = _hours_since(oldest)
    if count == 0:
        return _check(cid, "workload", label, "ok", "Nothing waiting", link="requests", count=0, oldest_at=None, oldest_hours=None)
    status = "fail" if age is not None and age >= fail_h else "warn" if age is not None and age >= warn_h else "ok"
    waited = f"{age / 24:.0f} day{'s' if round(age / 24) != 1 else ''}" if age is not None and age >= 48 else f"{age:.0f} h"
    return _check(
        cid,
        "workload",
        label,
        status,
        f"{count} request{'s' if count != 1 else ''} {noun}",
        f"Oldest has waited {waited}",
        "requests",
        count=count,
        oldest_at=_iso(oldest),
        oldest_hours=age,
    )


def _signins(db: Session) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(hours=24)
    rows = (
        db.execute(select(AuditLog.new_values).where(AuditLog.action == "LOGIN_FAILED", AuditLog.created_at >= since).limit(5000))
        .scalars()
        .all()
    )
    names = {v.get("username") for v in rows if isinstance(v, dict) and v.get("username")}
    n = len(rows)
    status = "fail" if n >= FAILED_SIGNIN_FAIL else "warn" if n >= FAILED_SIGNIN_WARN else "ok"
    return _check(
        "failed_signins",
        "security",
        "Failed sign-ins (24 h)",
        status,
        f"{n} failed attempt{'s' if n != 1 else ''}",
        f"Across {len(names)} name{'s' if len(names) != 1 else ''}" if n else None,
        "audit-logs?category=security",
        count=n,
        names=len(names),
    )


def _accounts(db: Session) -> list[dict[str, Any]]:
    cutoff = datetime.now(UTC) - timedelta(days=PENDING_ACCOUNT_DAYS)
    stale = (
        db.scalar(
            select(func.count(User.id)).where(User.must_change_password.is_(True), User.is_active.is_(True), User.created_at < cutoff)
        )
        or 0
    )
    admins = db.scalar(select(func.count(User.id)).where(User.role == Role.ADMIN, User.is_active.is_(True))) or 0
    return [
        _check(
            "stale_accounts",
            "security",
            "Unactivated accounts",
            "warn" if stale else "ok",
            f"{stale} waiting over {PENDING_ACCOUNT_DAYS} days" if stale else "None overdue",
            "Still on their temporary password. Remind them or disable the account." if stale else None,
            "users",
            count=stale,
        ),
        _check(
            "admins",
            "security",
            "Active admins",
            "warn" if admins < 2 else "ok",
            f"{admins} active admin{'s' if admins != 1 else ''}",
            "Only one admin: if that account is locked out nobody can manage the system." if admins < 2 else None,
            "users",
            count=admins,
        ),
    ]


def _safely(label: str, group: str, cid: str, fn: Callable[[], Any], db: Session) -> list[dict[str, Any]]:
    try:
        out = fn()
        return out if isinstance(out, list) else [out]
    except Exception as exc:  # noqa: BLE001 - one broken check must not hide the others
        db.rollback()
        return [_check(cid, group, label, "fail", "Could not run this check", f"{type(exc).__name__}: {exc}"[:200])]


def overview(db: Session) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for label, group, cid, fn in (
        ("Database", "platform", "database", lambda: _database(db)),
        ("Database schema", "platform", "migrations", lambda: _migrations(db)),
        ("File storage", "platform", "storage", _storage),
        ("Backups", "platform", "backups", _backups),
        ("PDF converter", "documents", "pdf", lambda: _pdf(db)),
        ("Template files", "documents", "templates", lambda: _templates(db)),
        ("Stored documents", "documents", "documents", lambda: _documents(db)),
        (
            "Review backlog",
            "workload",
            "review_backlog",
            lambda: _age_check(
                db,
                "review_backlog",
                "Waiting for review",
                _REVIEWING,
                LetterRequest.requested_at,
                REVIEW_WARN_HOURS,
                REVIEW_FAIL_HOURS,
                "waiting for review",
            ),
        ),
        (
            "Generation backlog",
            "workload",
            "generation_backlog",
            lambda: _age_check(
                db,
                "generation_backlog",
                "Approved, not generated",
                workflow.GENERATABLE,
                LetterRequest.updated_at,
                GENERATE_WARN_HOURS,
                GENERATE_FAIL_HOURS,
                "approved, not generated",
            ),
        ),
        ("Failed sign-ins", "security", "failed_signins", lambda: _signins(db)),
        ("Accounts", "security", "accounts", lambda: _accounts(db)),
    ):
        checks += _safely(label, group, cid, fn, db)
    counts = {s: sum(1 for c in checks if c["status"] == s) for s in ("ok", "warn", "fail", "unknown")}
    overall = "fail" if counts["fail"] else "warn" if counts["warn"] else "ok"
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "status": overall,
        "counts": counts,
        "checks": checks,
        "app": {
            "version": APP_VERSION,
            "started_at": PROCESS_STARTED.isoformat(),
            "uptime_seconds": round((datetime.now(UTC) - PROCESS_STARTED).total_seconds()),
        },
    }


# ------------------------------------------------------------------ trends
def trends(db: Session, days: int, tz_offset: int) -> dict[str, Any]:
    """Daily counts for the last ``days`` days (the viewer's own days, via ``tz_offset`` minutes east of UTC)."""
    offset = timedelta(minutes=tz_offset)
    today: date = (datetime.now(UTC) + offset).date()
    labels = [today - timedelta(days=days - 1 - i) for i in range(days)]
    start_utc = datetime.combine(labels[0], dtime.min) - offset

    def per_day(stamps: Any) -> list[int]:
        counts = dict.fromkeys(labels, 0)
        for ts in stamps:
            d = (_utc(ts) + offset).date()
            if d in counts:
                counts[d] += 1
        return [counts[d] for d in labels]

    return {
        "days": [d.isoformat() for d in labels],
        "series": {
            "requests": per_day(db.execute(select(LetterRequest.requested_at).where(LetterRequest.requested_at >= start_utc)).scalars()),
            "documents": per_day(db.execute(select(Letter.generated_at).where(Letter.generated_at >= start_utc)).scalars()),
            "pdf_failures": per_day(
                db.execute(select(PdfJob.created_at).where(PdfJob.ok.is_(False), PdfJob.created_at >= start_utc)).scalars()
            ),
            "failed_signins": per_day(
                db.execute(select(AuditLog.created_at).where(AuditLog.action == "LOGIN_FAILED", AuditLog.created_at >= start_utc)).scalars()
            ),
        },
    }
