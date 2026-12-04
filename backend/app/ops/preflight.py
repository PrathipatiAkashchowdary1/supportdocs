# ruff: noqa: E501 - the operator-facing messages are single long strings on purpose (one finding per line)
"""Deployment rehearsal: checks a server against docs/DEPLOYMENT.md and says what to fix.

    python -m app.ops.preflight [--url https://hr.example.com] [--backup-test] [--skip-pdf] [--strict] [--json]

Run it on the server, as the user the application runs as, with the production environment loaded (see the deployment guide), before
announcing the system, after every server change, and after restoring from a backup.

It only reads and probes: it changes nothing in the database or the storage folder. The two checks that write do so in a temporary
folder that is removed afterwards (the PDF conversion test and, with ``--backup-test``, a throwaway backup).

Exit code: 0 = no failures, 1 = at least one FAIL (with ``--strict``, a WARN counts too), 2 = could not start (bad arguments).
Each finding is PASS, WARN (works, but you probably want to fix it), FAIL (do not go live), or SKIP (not applicable or not checked).
"""
import argparse
import json
import os
import re
import shutil
import socket
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"
MIN_MYSQL = (8, 0, 16)
MIN_SECRET = 48
MIN_FREE_BYTES = 2 * 1024**3
MIN_PACKET = 16 * 1024**2
CERT_WARN_DAYS = 21
PLACEHOLDER = re.compile(r"change[-_ ]?me|example\.com|your[-_ ]|password123", re.IGNORECASE)


@dataclass
class Finding:
    status: str
    area: str
    title: str
    detail: str = ""
    fix: str = ""


def _f(status: str, area: str, title: str, detail: str = "", fix: str = "") -> Finding:
    return Finding(status, area, title, detail, fix)


# ------------------------------------------------------------------------------------------------ configuration
def check_python() -> list[Finding]:
    v = sys.version_info
    ok = (v.major, v.minor) >= (3, 12)
    return [_f(PASS if ok else FAIL, "System", "Python version", f"{v.major}.{v.minor}.{v.micro}", "" if ok else "Install Python 3.12 or newer.")]


def check_user() -> list[Finding]:
    geteuid = getattr(os, "geteuid", None)
    if geteuid is None:
        return [_f(SKIP, "System", "Running as an unprivileged user", "Not applicable on this operating system.")]
    if geteuid() == 0:
        return [_f(WARN, "System", "Running as root", "The application and its backups should run as a dedicated user.",
                   "Run this as the service user (for example: sudo -u hrletters ...) so permissions are tested as the service sees them.")]
    return [_f(PASS, "System", "Running as an unprivileged user")]


def check_config(settings: Any) -> list[Finding]:
    out: list[Finding] = []
    secret = settings.jwt_secret_key
    if PLACEHOLDER.search(secret):
        out.append(_f(FAIL, "Configuration", "JWT_SECRET_KEY", "Still a placeholder value.",
                      'Generate one: python3 -c "import secrets; print(secrets.token_urlsafe(48))"'))
    elif len(secret) < MIN_SECRET:
        out.append(_f(WARN if len(secret) >= 32 else FAIL, "Configuration", "JWT_SECRET_KEY", f"Only {len(secret)} characters.",
                      f"Use at least {MIN_SECRET} random characters."))
    else:
        out.append(_f(PASS, "Configuration", "JWT_SECRET_KEY", f"{len(secret)} characters."))

    url = settings.database_url
    if PLACEHOLDER.search(url):
        out.append(_f(FAIL, "Configuration", "DATABASE_URL", "Still contains a placeholder (for example CHANGE-ME).", "Put the real database password in."))
    elif url.startswith("sqlite"):
        out.append(_f(WARN, "Configuration", "DATABASE_URL", "SQLite is for development and tests only.", "Use MySQL 8.0.16+ in production."))
    elif url.startswith("mysql"):
        out.append(_f(PASS, "Configuration", "DATABASE_URL", "MySQL."))
    else:
        out.append(_f(FAIL, "Configuration", "DATABASE_URL", f"Unsupported database '{url.split(':', 1)[0]}'.", "Use mysql+pymysql://..."))

    if not os.path.isabs(settings.storage_path):
        out.append(_f(WARN, "Configuration", "STORAGE_PATH", f"'{settings.storage_path}' is relative to wherever the process starts.",
                      "Use an absolute path such as /var/lib/hr-letters/storage."))
    else:
        out.append(_f(PASS, "Configuration", "STORAGE_PATH", settings.storage_path))

    if not settings.backup_dir:
        out.append(_f(WARN, "Configuration", "BACKUP_DIR", "Not set: backups are not monitored on the System health page.",
                      "Set BACKUP_DIR to the folder the backup timer writes to."))
    elif not os.path.isabs(settings.backup_dir):
        out.append(_f(WARN, "Configuration", "BACKUP_DIR", f"'{settings.backup_dir}' is relative.", "Use an absolute path."))
    else:
        out.append(_f(PASS, "Configuration", "BACKUP_DIR", settings.backup_dir))

    local = [o for o in settings.cors_origin_list if "localhost" in o or "127.0.0.1" in o]
    if local:
        out.append(_f(WARN, "Configuration", "CORS_ORIGINS", f"Allows development origins: {', '.join(local)}.",
                      "With the one-origin nginx setup, remove it or set your real https:// address."))
    else:
        out.append(_f(PASS, "Configuration", "CORS_ORIGINS", ", ".join(settings.cors_origin_list) or "(none: same-origin only)"))
    return out


# ------------------------------------------------------------------------------------------------ folders and disk
def _writable(folder: Path) -> str | None:
    """None when a file can be created and removed in the folder, else the reason."""
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".preflight-"):
            pass
        return None
    except OSError as exc:
        return str(exc)


def check_folder(area: str, label: str, folder: Path, must_exist: bool = True) -> list[Finding]:
    if not folder.is_dir():
        return [_f(FAIL if must_exist else WARN, area, f"{label} folder", f"{folder} does not exist.", f"Create it and give the service user write access: install -d -o hrletters {folder}")]
    problem = _writable(folder)
    if problem:
        return [_f(FAIL, area, f"{label} folder is writable", problem, f"Give the service user write access to {folder}.")]
    free = shutil.disk_usage(folder).free
    gb = free / 1024**3
    if free < MIN_FREE_BYTES:
        return [_f(WARN, area, f"{label} folder disk space", f"{gb:.1f} GB free.", "Free up space; PDFs and backups grow with use.")]
    return [_f(PASS, area, f"{label} folder", f"{folder} is writable, {gb:.0f} GB free.")]


def check_templates(storage_root: Path) -> list[Finding]:
    folder = storage_root / "templates"
    files = sorted(folder.rglob("*.docx")) if folder.is_dir() else []
    if not files:
        return [_f(WARN, "Storage", "Template files", f"No .docx files under {folder}.",
                   "Upload templates in the app (Templates page), or restore the storage folder from a backup. They are not in git.")]
    return [_f(PASS, "Storage", "Template files", f"{len(files)} template file(s).")]


# ------------------------------------------------------------------------------------------------ database
def _version_tuple(text: str) -> tuple[int, ...]:
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", text)
    return tuple(int(x) for x in m.groups()) if m else ()


def check_database() -> list[Finding]:
    from sqlalchemy import text  # noqa: PLC0415 - imported late so a bad configuration is reported rather than crashing

    from app.database.session import get_engine  # noqa: PLC0415
    from app.services import health  # noqa: PLC0415

    out: list[Finding] = []
    engine = get_engine()
    try:
        conn = engine.connect()
    except Exception as exc:  # noqa: BLE001
        return [_f(FAIL, "Database", "Connection", str(exc).splitlines()[0][:200],
                   "Check DATABASE_URL, that MySQL is running, and the user's host and password.")]
    with conn:
        out.append(_f(PASS, "Database", "Connection", engine.url.render_as_string(hide_password=True)))
        if engine.dialect.name == "mysql":
            version = str(conn.execute(text("select version()")).scalar())
            if "mariadb" in version.lower():
                out.append(_f(WARN, "Database", "MySQL version", f"{version} is MariaDB; the schema is built and tested for MySQL 8.",
                              "Use MySQL 8.0.16 or newer."))
            elif _version_tuple(version) and _version_tuple(version) >= MIN_MYSQL:
                out.append(_f(PASS, "Database", "MySQL version", version))
            else:
                out.append(_f(FAIL, "Database", "MySQL version", f"{version}: older than 8.0.16 ignores the check constraints.", "Upgrade MySQL to 8.0.16 or newer."))
            charset = str(conn.execute(text("select @@character_set_database")).scalar())
            out.append(_f(PASS if charset == "utf8mb4" else FAIL, "Database", "Character set", charset,
                          "" if charset == "utf8mb4" else "ALTER DATABASE hr_letters CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci; (existing tables need converting too)"))
            packet = int(conn.execute(text("select @@max_allowed_packet")).scalar() or 0)
            if packet < MIN_PACKET:
                out.append(_f(WARN, "Database", "max_allowed_packet", f"{packet // 1024**2} MB: a large PDF may not be saved.", "Set max_allowed_packet=64M in the MySQL configuration."))
            else:
                out.append(_f(PASS, "Database", "max_allowed_packet", f"{packet // 1024**2} MB"))
        else:
            out.append(_f(SKIP, "Database", "MySQL-specific checks", f"Database is {engine.dialect.name}."))

    from app.database.session import session_factory  # noqa: PLC0415

    with session_factory()() as db:
        migrations = health._migrations(db)  # noqa: SLF001 - same logic as the System health page
        status = {"ok": PASS, "fail": FAIL}.get(migrations["status"], WARN)
        out.append(_f(status, "Database", "Schema version", migrations["headline"], migrations.get("detail") or ""))
        from sqlalchemy import func, select  # noqa: PLC0415

        from app.models import Role, User  # noqa: PLC0415

        try:
            admins = db.scalar(select(func.count(User.id)).where(User.role == Role.ADMIN, User.is_active.is_(True))) or 0
        except Exception as exc:  # noqa: BLE001
            out.append(_f(SKIP, "Database", "Administrators", f"Could not count: {str(exc).splitlines()[0][:120]}"))
        else:
            if admins == 0:
                out.append(_f(FAIL, "Database", "Administrators", "No active administrator.", "python -m app.seed --admin-only"))
            elif admins == 1:
                out.append(_f(WARN, "Database", "Administrators", "Only one active administrator.", "Create a second one so a lost password cannot lock everyone out."))
            else:
                out.append(_f(PASS, "Database", "Administrators", f"{admins} active."))
    return out


# ------------------------------------------------------------------------------------------------ PDF and fonts
def check_pdf() -> list[Finding]:
    from docx import Document  # noqa: PLC0415

    from app.document_engine.pdf import PdfConversionError, convert_docx_to_pdf, validate_pdf_data  # noqa: PLC0415

    with tempfile.TemporaryDirectory(prefix="preflight-pdf-") as tmp:
        docx, pdf = Path(tmp) / "probe.docx", Path(tmp) / "probe.pdf"
        doc = Document()
        doc.add_paragraph("Deployment rehearsal: if you can read this in a PDF, conversion works.")
        doc.save(str(docx))
        started = time.monotonic()
        try:
            convert_docx_to_pdf(docx, pdf)
            validate_pdf_data(pdf.read_bytes())
        except PdfConversionError as exc:
            return [_f(FAIL, "PDF", "DOCX to PDF conversion", str(exc)[:300], "Install LibreOffice (libreoffice-writer) and make sure the service user can run it.")]
        except Exception as exc:  # noqa: BLE001
            return [_f(FAIL, "PDF", "DOCX to PDF conversion", f"{type(exc).__name__}: {exc}"[:300])]
    secs = time.monotonic() - started
    return [_f(PASS, "PDF", "DOCX to PDF conversion", f"Worked in {secs:.1f} s (the first run after boot is the slowest).")]


def template_fonts(storage_root: Path) -> set[str]:
    """Font names used inside the template files (document, styles and theme parts)."""
    names: set[str] = set()
    folder = storage_root / "templates"
    for path in folder.rglob("*.docx") if folder.is_dir() else []:
        try:
            with zipfile.ZipFile(path) as z:
                for part in z.namelist():
                    if not part.startswith("word/") or not part.endswith(".xml"):
                        continue
                    xml = z.read(part).decode("utf-8", "ignore")
                    for tag in re.findall(r"<w:rFonts\b[^>]*>", xml):  # not <w:lang w:eastAsia="en-US">, which is a language
                        names.update(re.findall(r'w:(?:ascii|hAnsi|cs|eastAsia)="([^"]+)"', tag))
                    names.update(re.findall(r'<a:latin typeface="([^"]+)"', xml))
        except (zipfile.BadZipFile, OSError):
            continue
    return {n.strip() for n in names if n.strip() and not n.startswith(("+", "minor", "major")) and not re.fullmatch(r"[+\-\w]*(Theme|theme)[\w]*", n)}


def installed_fonts() -> set[str] | None:
    """Lower-cased family names known to fontconfig, or None when fc-list is not available."""
    import subprocess  # noqa: PLC0415

    exe = shutil.which("fc-list")
    if not exe:
        return None
    try:
        raw = subprocess.run([exe, ":", "family"], capture_output=True, text=True, timeout=30, check=False).stdout  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return None
    return {part.strip().lower() for line in raw.splitlines() for part in line.split(",") if part.strip()}


def check_fonts(storage_root: Path, fonts: Callable[[], set[str] | None] = installed_fonts) -> list[Finding]:
    used = template_fonts(storage_root)
    if not used:
        return [_f(SKIP, "PDF", "Template fonts", "No template files to inspect.")]
    have = fonts()
    if have is None:
        return [_f(SKIP, "PDF", "Template fonts", f"fc-list not found; cannot compare. Fonts used: {', '.join(sorted(used))}.",
                   "Install fontconfig, or compare the list by hand.")]
    missing = sorted(n for n in used if n.lower() not in have)
    if missing:
        return [_f(WARN, "PDF", "Template fonts", f"Not installed here: {', '.join(missing)}. LibreOffice will substitute another font, which can change line breaks and pages.",
                   "Install those fonts (or metric-compatible ones such as fonts-liberation), then check every template with Preview.")]
    return [_f(PASS, "PDF", "Template fonts", f"All {len(used)} font(s) used by the templates are installed.")]


# ------------------------------------------------------------------------------------------------ backups
def check_backup_tools(database_url: str) -> list[Finding]:
    if not database_url.startswith("mysql"):
        return [_f(SKIP, "Backups", "MySQL client programs", "Only needed for MySQL.")]
    out: list[Finding] = []
    for name in ("mysqldump", "mysql"):
        exe = os.environ.get(f"{name.upper()}_BIN") or name
        found = exe if Path(exe).is_file() else shutil.which(exe)
        if found:
            out.append(_f(PASS, "Backups", name, found))
        else:
            out.append(_f(FAIL, "Backups", name, "Not found.", f"Install the MySQL client package, or set {name.upper()}_BIN to its full path."))
    return out


def check_backup_run() -> list[Finding]:
    from app.ops import backup  # noqa: PLC0415

    with tempfile.TemporaryDirectory(prefix="preflight-backup-") as tmp:
        try:
            path = backup.create(Path(tmp), keep=1)
            problems = backup.verify(path)
        except backup.BackupError as exc:
            return [_f(FAIL, "Backups", "Test backup", str(exc)[:300], "See docs/BACKUP_AND_RESTORE.md, section Troubleshooting.")]
        if problems:
            return [_f(FAIL, "Backups", "Test backup", "; ".join(problems)[:300])]
        size = sum(p.stat().st_size for p in path.iterdir())
    return [_f(PASS, "Backups", "Test backup", f"Created and verified ({size / 1024:.0f} KB). It was deleted again; restore it yourself in a drill (see the backup guide).")]


def check_backup_recent(backup_dir: str | None) -> list[Finding]:
    if not backup_dir:
        return [_f(SKIP, "Backups", "Latest scheduled backup", "BACKUP_DIR is not set.")]
    latest = Path(backup_dir) / "LATEST.json"
    if not latest.is_file():
        return [_f(WARN, "Backups", "Latest scheduled backup", "No backup has been made yet.", "systemctl start hr-letters-backup, then read: journalctl -u hr-letters-backup")]
    try:
        info = json.loads(latest.read_text(encoding="utf-8"))
        when = datetime.fromisoformat(info["created_at"])
    except (OSError, ValueError, KeyError):
        return [_f(WARN, "Backups", "Latest scheduled backup", "LATEST.json is unreadable.")]
    if not info.get("ok"):
        return [_f(FAIL, "Backups", "Latest scheduled backup", f"The last attempt failed: {info.get('error', 'no message')}")]
    age = (datetime.now(UTC) - (when if when.tzinfo else when.replace(tzinfo=UTC))).total_seconds() / 3600
    return [_f(PASS if age <= 26 else WARN, "Backups", "Latest scheduled backup", f"{age:.0f} hours ago.", "" if age <= 26 else "The daily timer is not running; check: systemctl list-timers hr-letters-backup")]


# ------------------------------------------------------------------------------------------------ systemd (Linux)
def check_systemd(unit_dir: Path = Path("/etc/systemd/system"), run: Callable[[list[str]], str] | None = None) -> list[Finding]:
    import subprocess  # noqa: PLC0415

    def default_run(cmd: list[str]) -> str:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False).stdout.strip()  # noqa: S603

    if run is None and not shutil.which("systemctl"):
        return [_f(SKIP, "Services", "systemd units", "systemctl not found (not a systemd server).")]
    runner = run or default_run
    out: list[Finding] = []
    service = unit_dir / "hr-letters.service"
    if service.is_file():
        text = service.read_text(encoding="utf-8", errors="ignore")
        if "--proxy-headers" in text and "--forwarded-allow-ips" in text:
            out.append(_f(PASS, "Services", "Client address handling", "uvicorn trusts the proxy headers."))
        else:
            out.append(_f(FAIL, "Services", "Client address handling", "hr-letters.service lacks --proxy-headers / --forwarded-allow-ips.",
                          "Without them every user shares one sign-in rate limit and the activity log shows 127.0.0.1. Copy deploy/hr-letters.service."))
    else:
        out.append(_f(WARN, "Services", "hr-letters.service", f"Not found in {unit_dir}.", "Copy deploy/hr-letters.service there and run systemctl daemon-reload."))
    for unit, fix in (("hr-letters", "systemctl enable --now hr-letters"), ("hr-letters-backup.timer", "systemctl enable --now hr-letters-backup.timer")):
        state = runner(["systemctl", "is-active", unit])
        out.append(_f(PASS if state == "active" else FAIL, "Services", unit, state or "unknown", "" if state == "active" else fix))
    enabled = runner(["systemctl", "is-enabled", "hr-letters"])
    if enabled and enabled != "enabled":
        out.append(_f(WARN, "Services", "hr-letters starts at boot", enabled, "systemctl enable hr-letters"))
    return out


# ------------------------------------------------------------------------------------------------ the public address
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
        return None


def _get(url: str, timeout: int = 15, follow: bool = True) -> tuple[int, dict[str, str], str]:
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "hr-letters-preflight"})  # noqa: S310 - the operator supplies the URL
    try:
        with opener.open(req, timeout=timeout) as resp:  # noqa: S310
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read(65536).decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read(65536).decode("utf-8", "ignore")


def cert_days_left(host: str, port: int) -> int:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=15) as sock, ctx.wrap_socket(sock, server_hostname=host) as tls:
        cert = tls.getpeercert() or {}
    expires = datetime.strptime(str(cert["notAfter"]), "%b %d %H:%M:%S %Y %Z").replace(tzinfo=UTC)
    return (expires - datetime.now(UTC)).days


def check_url(url: str, get: Callable[..., tuple[int, dict[str, str], str]] = _get, cert: Callable[[str, int], int] = cert_days_left) -> list[Finding]:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return [_f(FAIL, "Public address", "URL", f"'{url}' is not a valid http(s) address.")]
    base = f"{parsed.scheme}://{parsed.netloc}"
    out: list[Finding] = []
    if parsed.scheme != "https":
        out.append(_f(FAIL, "Public address", "HTTPS", "The address is not https.", "Serve the site over HTTPS (certbot --nginx)."))
    try:
        status, headers, body = get(f"{base}/api/health")
    except (urllib.error.URLError, OSError, ssl.SSLError) as exc:
        return [*out, _f(FAIL, "Public address", "Reaching the API", str(getattr(exc, "reason", exc))[:200],
                         "Check DNS, the firewall, the TLS certificate and that nginx and the API are running.")]
    healthy = status == 200 and '"ok"' in body
    out.append(_f(PASS if healthy else FAIL, "Public address", "GET /api/health", f"HTTP {status}", "" if healthy else "nginx is not proxying /api to the API (127.0.0.1:8000)."))

    for header, label in (("strict-transport-security", "HSTS header"), ("x-content-type-options", "X-Content-Type-Options header")):
        out.append(_f(PASS if header in headers else WARN, "Public address", label, "" if header in headers else "Missing.", "" if header in headers else "Use the headers in deploy/nginx-hr-letters.conf."))

    for path in ("/api/docs", "/api/openapi.json"):
        code = get(f"{base}{path}")[0]
        out.append(_f(PASS if code == 404 else WARN, "Public address", f"{path} is not public", f"HTTP {code}", "" if code == 404 else "Block it in nginx (see the provided config)."))

    code, hdrs, text = get(f"{base}/")
    out.append(_f(PASS if code == 200 and "html" in hdrs.get("content-type", "") else FAIL, "Public address", "The web app loads", f"HTTP {code}", "Build the frontend and point nginx root at frontend/dist."))
    code, hdrs, _ = get(f"{base}/admin/requests/1")
    out.append(_f(PASS if code == 200 and "html" in hdrs.get("content-type", "") else FAIL, "Public address", "Deep links and refresh work", f"HTTP {code}", "nginx needs: location / { try_files $uri /index.html; }"))

    if parsed.scheme == "https":
        try:
            days = cert(parsed.hostname, parsed.port or 443)
            out.append(_f(PASS if days >= CERT_WARN_DAYS else WARN, "Public address", "TLS certificate", f"{days} days left.", "" if days >= CERT_WARN_DAYS else "Renewal is not working: certbot renew --dry-run"))
        except (OSError, ssl.SSLError, KeyError, ValueError) as exc:
            out.append(_f(WARN, "Public address", "TLS certificate", f"Could not read expiry: {exc}"[:200]))
        try:
            code = get(f"http://{parsed.netloc.split(':')[0]}/", follow=False)[0]
            out.append(_f(PASS if code in (301, 302, 307, 308) else WARN, "Public address", "HTTP redirects to HTTPS", f"HTTP {code}", "" if code in (301, 302, 307, 308) else "Add the port-80 redirect server block."))
        except urllib.error.HTTPError as exc:
            out.append(_f(PASS if exc.code in (301, 302, 307, 308) else WARN, "Public address", "HTTP redirects to HTTPS", f"HTTP {exc.code}"))
        except (urllib.error.URLError, OSError):
            out.append(_f(WARN, "Public address", "HTTP redirects to HTTPS", "Port 80 is not answering.", "Open port 80 only to redirect to HTTPS (certbot also needs it)."))
    return out


# ------------------------------------------------------------------------------------------------ run
def _guard(fn: Callable[[], list[Finding]], area: str, title: str) -> list[Finding]:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - one broken check must not hide the others
        return [_f(FAIL, area, title, f"The check itself failed: {type(exc).__name__}: {exc}"[:300])]


def run(url: str | None = None, backup_test: bool = False, skip_pdf: bool = False) -> list[Finding]:
    findings = _guard(check_python, "System", "Python version") + _guard(check_user, "System", "User")
    try:
        from app.core.config import get_settings  # noqa: PLC0415

        settings = get_settings()
    except Exception as exc:  # noqa: BLE001
        findings.append(_f(FAIL, "Configuration", "Environment", f"{str(exc).splitlines()[0] if str(exc) else type(exc).__name__}",
                           "Load the environment first: set -a; . /etc/hr-letters/env; set +a   (DATABASE_URL and JWT_SECRET_KEY are required)"))
        return findings + (check_url(url) if url else [])
    findings += _guard(lambda: check_config(settings), "Configuration", "Settings")
    root = settings.storage_root
    findings += _guard(lambda: check_folder("Storage", "Storage", root), "Storage", "Storage folder")
    findings += _guard(lambda: check_templates(root), "Storage", "Template files")
    if settings.backup_dir:
        findings += _guard(lambda: check_folder("Backups", "Backup", Path(settings.backup_dir or "")), "Backups", "Backup folder")
    findings += _guard(check_database, "Database", "Database")
    findings += _guard(lambda: check_backup_tools(settings.database_url), "Backups", "MySQL client programs")
    findings += _guard(lambda: check_backup_recent(settings.backup_dir), "Backups", "Latest scheduled backup")
    if backup_test:
        findings += _guard(check_backup_run, "Backups", "Test backup")
    if skip_pdf:
        findings.append(_f(SKIP, "PDF", "DOCX to PDF conversion", "Skipped (--skip-pdf)."))
    else:
        findings += _guard(check_pdf, "PDF", "DOCX to PDF conversion")
    findings += _guard(lambda: check_fonts(root), "PDF", "Template fonts")
    findings += _guard(check_systemd, "Services", "systemd units")
    if url:
        findings += _guard(lambda: check_url(url), "Public address", "Public address")
    else:
        findings.append(_f(SKIP, "Public address", "Web checks", "Pass --url https://your-domain to test nginx, HTTPS and headers."))
    return findings


MANUAL = (
    "Two things this script cannot see for you:\n"
    "  1. Client addresses: sign in with a wrong password from your own computer, then open Admin > Activity logs > Needs attention.\n"
    "     The entry must show YOUR address, not 127.0.0.1.\n"
    "  2. A real restore: take a backup, restore it on a scratch machine and generate a document (docs/BACKUP_AND_RESTORE.md, section 6)."
)


def summarize(findings: list[Finding], strict: bool = False) -> tuple[dict[str, int], int]:
    counts = {s: sum(1 for f in findings if f.status == s) for s in (PASS, WARN, FAIL, SKIP)}
    bad = counts[FAIL] + (counts[WARN] if strict else 0)
    return counts, (1 if bad else 0)


def render(findings: list[Finding]) -> str:
    lines: list[str] = []
    area = ""
    for f in findings:
        if f.area != area:
            area = f.area
            lines += ["", area]
        lines.append(f"  [{f.status}] {f.title}" + (f": {f.detail}" if f.detail else ""))
        if f.fix and f.status in (WARN, FAIL):
            lines.append(f"         -> {f.fix}")
    return "\n".join(lines).lstrip("\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.ops.preflight", description="Check this server against the deployment guide.")
    ap.add_argument("--url", help="public address to probe, e.g. https://hr.example.com")
    ap.add_argument("--backup-test", action="store_true", help="also create and verify a throwaway backup (reads the whole database)")
    ap.add_argument("--skip-pdf", action="store_true", help="skip the LibreOffice conversion test")
    ap.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)
    findings = run(args.url, args.backup_test, args.skip_pdf)
    counts, code = summarize(findings, args.strict)
    if args.json:
        print(json.dumps({"counts": counts, "exit_code": code, "findings": [asdict(f) for f in findings]}, indent=2))
    else:
        print(render(findings))
        print(f"\n{counts[PASS]} passed, {counts[WARN]} warning(s), {counts[FAIL]} failure(s), {counts[SKIP]} skipped.")
        print("RESULT: " + ("NOT READY - fix the FAIL lines above." if counts[FAIL] else "No blocking problems." if not (args.strict and counts[WARN]) else "Warnings present (--strict)."))
        print("\n" + MANUAL)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
