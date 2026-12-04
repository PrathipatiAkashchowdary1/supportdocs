import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docx import Document
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import APP_VERSION, get_settings
from app.database.session import get_db
from app.document_engine.pdf import PdfConversionError, _find_soffice
from app.models import AppSetting, Company, Consultancy, Employee, Letter, LetterRequest, LetterStatus, LetterTemplate, User
from app.routers.deps import current_user, require_admin
from app.services import app_settings, audit, documents, storage, workflow

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


def _payload(db: Session) -> dict[str, Any]:
    updated: dict[str, dict[str, Any]] = {}
    for row in db.execute(select(AppSetting)).scalars():
        if row.key in app_settings.DEFAULTS:
            who = db.get(User, row.updated_by) if row.updated_by else None
            updated[row.key] = {"at": row.updated_at.isoformat(), "by": who.username if who else None}
    return {
        "values": app_settings.load_all(db),
        "defaults": app_settings.DEFAULTS,
        "options": {"date_formats": [{"value": k, "label": v} for k, v in app_settings.DATE_FORMATS.items()]},
        "updated": updated,
    }


@router.get("")
def get_settings_values(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    return _payload(db)


@router.put("")
def update_settings(
    body: SettingsUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    """Partial update. Every value is validated on the server; unknown keys and invalid values are refused with per-key messages."""
    current = app_settings.load_all(db)
    clean = app_settings.validate_update(body.values, current)
    changed = {k: v for k, v in clean.items() if current[k] != v}
    for key, value in changed.items():
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=value, updated_by=admin.id))
        else:
            row.value, row.updated_by = value, admin.id
    if changed:
        audit.log(db, request, admin, "SETTINGS_UPDATED", "settings", None, old={k: current[k] for k in changed}, new=changed)
    db.commit()
    app_settings.invalidate()
    return _payload(db)


@router.get("/public")
def public_settings(_: User = Depends(current_user)) -> dict:
    """The few settings the UI needs to behave correctly for every role (no admin-only detail)."""
    cfg = app_settings.current()
    return {
        "block_incomplete_requests": cfg.block_incomplete,
        "payslip_holidays": [f"{m:02d}-{d:02d}" for m, d in cfg.holidays],
    }


# ------------------------------------------------------------------ system status (read-only)
def _scalar(db: Session, sql: str) -> Any:
    try:
        return db.execute(text(sql)).scalar()
    except Exception:  # noqa: BLE001 - informational only
        db.rollback()
        return None


def _storage_status() -> dict[str, Any]:
    root = storage.storage_root()
    info: dict[str, Any] = {"path": str(root), "exists": root.exists(), "writable": False, "free_bytes": None, "template_files": 0}
    if root.exists():
        try:
            with tempfile.NamedTemporaryFile(dir=root):
                info["writable"] = True
        except OSError:
            pass
        info["free_bytes"] = shutil.disk_usage(root).free
        tpl = root / "templates"
        info["template_files"] = len(list(tpl.glob("*.docx"))) if tpl.exists() else 0
    return info


@router.get("/system")
def system_status(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    """Environment and health overview. Never includes secrets (JWT key, database URL/credentials)."""
    cfg = get_settings()
    dialect = db.get_bind().dialect.name
    db_version = _scalar(db, "select sqlite_version()" if dialect == "sqlite" else "select version()")
    try:
        soffice: dict[str, Any] = {"found": True, "path": _find_soffice()}
    except PdfConversionError as exc:
        soffice = {"found": False, "message": str(exc)}
    return {
        "app": {"name": "HR Letter Management System", "version": APP_VERSION, "time": datetime.now(UTC).isoformat()},
        "database": {"engine": dialect, "version": str(db_version) if db_version else None,
                     "schema_revision": _scalar(db, "select version_num from alembic_version")},
        "pdf": soffice,
        "storage": _storage_status(),
        "limits": {
            "session_minutes": cfg.jwt_access_token_expire_minutes, "login_attempts_per_minute": cfg.login_rate_limit_per_minute,
            "max_upload_bytes": cfg.max_upload_size, "pdf_timeout_seconds": cfg.soffice_timeout_seconds,
            "allowed_origins": cfg.cors_origin_list,
        },
        "counts": {
            "users": db.scalar(select(func.count(User.id))) or 0,
            "active_users": db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0,
            "consultancies": db.scalar(select(func.count(Consultancy.id))) or 0,
            "companies": db.scalar(select(func.count(Company.id)).where(Company.is_active.is_(True))) or 0,
            "employees": db.scalar(select(func.count(Employee.id))) or 0,
            "templates": db.scalar(select(func.count(LetterTemplate.id)).where(LetterTemplate.is_active.is_(True))) or 0,
            "requests_open": db.scalar(select(func.count(LetterRequest.id)).where(LetterRequest.status.in_(workflow.OPEN_STATUSES))) or 0,
            "documents": db.scalar(select(func.count(Letter.id)).where(Letter.status == LetterStatus.AVAILABLE)) or 0,
        },
    }


@router.post("/system/test-pdf")
def test_pdf(request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict:
    """Convert a tiny document to PDF to prove the converter works on this server. Nothing is stored."""
    started = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="hrms-selftest-") as tmp:
            docx, pdf = Path(tmp) / "selftest.docx", Path(tmp) / "selftest.pdf"
            doc = Document()
            doc.add_paragraph("PDF conversion self-test")
            doc.save(str(docx))
            documents.convert_timed(db, docx, pdf, "selftest")
            data = pdf.read_bytes()
            documents.validate_pdf_data(data)
        result: dict[str, Any] = {"ok": True, "ms": round((time.perf_counter() - started) * 1000), "bytes": len(data)}
    except PdfConversionError as exc:
        result = {"ok": False, "error": str(exc)}
    audit.log(db, request, admin, "SYSTEM_PDF_TEST", "system", None, new={"ok": result["ok"]})
    db.commit()
    return result
