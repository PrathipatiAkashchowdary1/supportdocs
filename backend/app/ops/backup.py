"""Backup, verify and restore for the HR Letter system.

    python -m app.ops.backup create  [--dir DIR] [--keep N] [--no-storage]
    python -m app.ops.backup verify  BACKUP
    python -m app.ops.backup restore BACKUP --yes [--skip-db] [--skip-storage]
    python -m app.ops.backup list    [--dir DIR]

What a backup contains, and why both parts matter:

* the **database**: all records *and every generated PDF* (``letters.pdf_data``);
* the **storage folder**: the uploaded template DOCX files. They exist nowhere else (they are not in git), and without them documents
  cannot be generated.

A backup is one folder, ``hrl-YYYYmmdd-HHMMSS``, holding ``database.*``, ``storage.tar.gz`` and ``manifest.json`` (with a SHA-256 of
each file). It is built in a ``.partial`` folder and renamed only when complete and verified, so a crash never leaves something that
looks like a good backup. ``LATEST.json`` in the backup directory records the outcome of the most recent attempt (the System health
page reads it, so a failing backup is noticed).

Supported databases: MySQL (production; needs the ``mysqldump`` and ``mysql`` client programs on PATH) and SQLite (development and tests).
The database password is passed to the client through the environment (``MYSQL_PWD``), never on the command line.
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url

from app.core.config import APP_VERSION, get_settings

PREFIX = "hrl-"
STORAGE_ARCHIVE = "storage.tar.gz"
MANIFEST = "manifest.json"
LATEST = "LATEST.json"
LOCK = ".backup.lock"
LOCK_STALE = timedelta(hours=6)
DUMP_MARKER = b"-- Dump completed"


class BackupError(RuntimeError):
    """Something prevented a backup, verification or restore. The message is meant for the operator."""


# ------------------------------------------------------------------ small helpers
def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _target() -> URL:
    url = make_url(get_settings().database_url)
    if url.get_backend_name() not in ("mysql", "sqlite"):
        raise BackupError(f"Unsupported database '{url.get_backend_name()}'. Backups support MySQL and SQLite.")
    return url


def _tool(name: str) -> list[str]:
    """The command for a MySQL client program. Override with MYSQLDUMP_BIN / MYSQL_BIN (e.g. a full path)."""
    exe = os.environ.get(f"{name.upper()}_BIN") or name
    return [exe]


def _mysql_args(url: URL) -> list[str]:
    args = [f"--host={url.host or 'localhost'}", f"--port={url.port or 3306}"]
    if url.username:
        args.append(f"--user={url.username}")
    return args


def _mysql_env(url: URL) -> dict[str, str]:
    env = dict(os.environ)
    if url.password:
        env["MYSQL_PWD"] = url.password  # the environment, not the command line, so it never shows in `ps`
    return env


def _backup_dir(arg: str | None) -> Path:
    d = arg or get_settings().backup_dir
    if not d:
        raise BackupError("No backup directory. Pass --dir or set BACKUP_DIR.")
    return Path(d).expanduser().resolve()


def _is_backup(p: Path) -> bool:
    return p.is_dir() and p.name.startswith(PREFIX) and not p.name.endswith(".partial") and (p / MANIFEST).exists()


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------ database
def dump_sqlite(url: URL, out_gz: Path) -> None:
    src = Path(url.database or "")
    if not src.exists():
        raise BackupError(f"SQLite database not found: {src}")
    with tempfile.TemporaryDirectory(prefix="hrl-sqlite-") as tmp:
        copy = Path(tmp) / "db.sqlite"
        source, dest = sqlite3.connect(src), sqlite3.connect(copy)
        try:
            source.backup(dest)  # a consistent snapshot even while the app is writing
        finally:
            dest.close()
            source.close()
        with copy.open("rb") as f_in, gzip.open(out_gz, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)


def dump_mysql(url: URL, out_gz: Path) -> None:
    """mysqldump into a gzip file. ``--single-transaction`` gives a consistent snapshot without locking the app, and ``--hex-blob``
    keeps the binary PDFs safe through any character-set handling."""
    cmd = [
        *_tool("mysqldump"), "--single-transaction", "--quick", "--hex-blob", "--no-tablespaces", "--default-character-set=utf8mb4",
        *_mysql_args(url), url.database or "",
    ]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=_mysql_env(url))
    except OSError as exc:
        raise BackupError(f"Cannot run mysqldump ({exc}). Install the MySQL client tools or set MYSQLDUMP_BIN.") from exc
    assert proc.stdout is not None and proc.stderr is not None
    tail = b""
    with gzip.open(out_gz, "wb") as out:
        for chunk in iter(lambda: proc.stdout.read(1024 * 1024), b""):  # type: ignore[union-attr]
            out.write(chunk)
            tail = (tail + chunk)[-4096:]
    err = proc.stderr.read().decode("utf-8", "replace").strip()
    if proc.wait() != 0:
        raise BackupError(f"mysqldump failed (exit {proc.returncode}): {err or 'no message'}")
    if DUMP_MARKER not in tail:
        raise BackupError("mysqldump finished but the dump is incomplete (no completion marker). Nothing was kept.")


def restore_mysql(url: URL, sql_gz: Path) -> None:
    cmd = [*_tool("mysql"), "--default-character-set=utf8mb4", *_mysql_args(url), url.database or ""]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=_mysql_env(url))
    except OSError as exc:
        raise BackupError(f"Cannot run mysql ({exc}). Install the MySQL client tools or set MYSQL_BIN.") from exc
    assert proc.stdin is not None and proc.stderr is not None
    try:
        with gzip.open(sql_gz, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                proc.stdin.write(chunk)
    except BrokenPipeError:
        pass  # mysql stopped reading: its exit code and message below say why
    finally:
        proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace").strip()
    if proc.wait() != 0:
        raise BackupError(f"mysql failed while restoring (exit {proc.returncode}): {err or 'no message'}")


def restore_sqlite(url: URL, db_gz: Path, stamp: str) -> Path | None:
    from app.database.session import get_engine  # noqa: PLC0415

    get_engine().dispose()  # release the file before replacing it
    dest = Path(url.database or "")
    aside = None
    if dest.exists():
        aside = dest.with_name(f"{dest.name}.pre-restore-{stamp}")
        dest.replace(aside)
    with gzip.open(db_gz, "rb") as f_in, dest.open("wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    return aside


def _db_facts() -> dict[str, Any]:
    """Row counts and schema revision for the manifest (best effort: never blocks a backup)."""
    from app.database.session import get_engine  # noqa: PLC0415

    facts: dict[str, Any] = {}
    try:
        with get_engine().connect() as c:
            for key, table, where in (("users", "users", ""), ("employees", "employees", ""), ("templates", "letter_templates", ""),
                                      ("documents", "letters", " where status = 'AVAILABLE'")):
                facts[key] = c.execute(text(f"select count(*) from {table}{where}")).scalar()
            try:
                facts["schema_revision"] = c.execute(text("select version_num from alembic_version")).scalar()
            except Exception:  # noqa: BLE001
                facts["schema_revision"] = None
    except Exception:  # noqa: BLE001
        pass
    return facts


# ------------------------------------------------------------------ storage
def archive_storage(root: Path, out: Path) -> int:
    count = 0
    with tarfile.open(out, "w:gz") as tar:
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.name != ".gitkeep":
                tar.add(path, arcname=f"storage/{path.relative_to(root).as_posix()}")
                count += 1
    return count


def restore_storage(archive: Path, root: Path, stamp: str) -> Path | None:
    with tempfile.TemporaryDirectory(prefix="hrl-restore-", dir=root.parent if root.parent.exists() else None) as tmp:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(tmp, filter="data")  # refuses absolute paths, '..' and special files
        extracted = Path(tmp) / "storage"
        extracted.mkdir(exist_ok=True)
        aside = None
        if root.exists():
            aside = root.with_name(f"{root.name}.pre-restore-{stamp}")
            root.replace(aside)
        shutil.move(str(extracted), str(root))
    return aside


# ------------------------------------------------------------------ create
def _acquire_lock(directory: Path) -> Path:
    lock = directory / LOCK
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        age = datetime.now(UTC) - datetime.fromtimestamp(lock.stat().st_mtime, UTC)
        if age < LOCK_STALE:
            raise BackupError("Another backup is running (lock file present). If it crashed, delete " + str(lock)) from None
        lock.unlink()
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(fd, "w") as f:
        f.write(str(os.getpid()))
    return lock


def create(directory: Path, keep: int | None = None, include_storage: bool = True) -> Path:
    """Make a backup in ``directory`` and return its folder. Raises BackupError (after recording the failure in LATEST.json)."""
    started = time.monotonic()
    directory.mkdir(parents=True, exist_ok=True)
    lock = _acquire_lock(directory)
    stamp = _stamp()
    final = directory / f"{PREFIX}{stamp}"
    work = directory / f"{PREFIX}{stamp}.partial"
    url = _target()
    try:
        if final.exists() or work.exists():
            raise BackupError(f"A backup named {final.name} already exists. Wait a second and retry.")
        work.mkdir()
        files: dict[str, dict[str, Any]] = {}
        db_name = "database.sql.gz" if url.get_backend_name() == "mysql" else "database.sqlite.gz"
        (dump_mysql if url.get_backend_name() == "mysql" else dump_sqlite)(url, work / db_name)
        files[db_name] = {}
        storage_files = 0
        root = get_settings().storage_root
        if include_storage and root.exists():
            storage_files = archive_storage(root, work / STORAGE_ARCHIVE)
            files[STORAGE_ARCHIVE] = {}
        for name in files:
            files[name] = {"bytes": (work / name).stat().st_size, "sha256": _sha256(work / name)}
        manifest = {
            "created_at": datetime.now(UTC).isoformat(), "app_version": APP_VERSION, "engine": url.get_backend_name(),
            "database": url.database, "storage_included": STORAGE_ARCHIVE in files, "storage_files": storage_files,
            "contents": _db_facts(), "files": files,
        }
        _write_json_atomic(work / MANIFEST, manifest)
        problems = verify(work)
        if problems:
            raise BackupError("The new backup failed its own verification: " + "; ".join(problems))
        work.rename(final)
        total = sum(f["bytes"] for f in files.values())
        if keep is not None:
            prune(directory, keep)
        _write_json_atomic(directory / LATEST, {
            "ok": True, "created_at": manifest["created_at"], "name": final.name, "bytes": total,
            "duration_seconds": round(time.monotonic() - started, 1), "engine": manifest["engine"], "error": None,
        })
        return final
    except Exception as exc:
        shutil.rmtree(work, ignore_errors=True)  # never leave something that looks like a backup
        _write_json_atomic(directory / LATEST, {
            "ok": False, "created_at": datetime.now(UTC).isoformat(), "name": None, "bytes": 0,
            "duration_seconds": round(time.monotonic() - started, 1), "engine": url.get_backend_name(), "error": str(exc)[:500],
        })
        raise exc if isinstance(exc, BackupError) else BackupError(str(exc)) from exc
    finally:
        lock.unlink(missing_ok=True)


def backups(directory: Path) -> list[Path]:
    return sorted((p for p in directory.iterdir() if _is_backup(p)), key=lambda p: p.name) if directory.exists() else []


def prune(directory: Path, keep: int) -> list[str]:
    """Delete the oldest backups beyond ``keep``. Only folders that look like our backups are ever touched."""
    if keep < 1:
        raise BackupError("--keep must be at least 1.")
    old = backups(directory)[:-keep]
    for p in old:
        shutil.rmtree(p)
    return [p.name for p in old]


# ------------------------------------------------------------------ verify
def verify(path: Path) -> list[str]:
    """Check a backup is complete and uncorrupted. Returns a list of problems (empty = good)."""
    manifest_file = path / MANIFEST
    if not manifest_file.exists():
        return [f"{MANIFEST} is missing"]
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        files: dict[str, dict[str, Any]] = manifest["files"]
    except (ValueError, KeyError):
        return [f"{MANIFEST} is not valid"]
    problems: list[str] = []
    if not any(n.startswith("database.") for n in files):
        problems.append("the manifest lists no database file")
    for name, info in files.items():
        f = path / name
        if not f.exists():
            problems.append(f"{name} is missing")
            continue
        if f.stat().st_size != info.get("bytes") or _sha256(f) != info.get("sha256"):
            problems.append(f"{name} does not match its checksum (damaged or changed)")
            continue
        try:
            problems += _check_contents(f, manifest)
        except (OSError, EOFError, tarfile.TarError, sqlite3.DatabaseError) as exc:
            problems.append(f"{name} cannot be read: {exc}")
    return problems


def _check_contents(f: Path, manifest: dict[str, Any]) -> list[str]:
    if f.name == "database.sql.gz":
        tail = b""
        with gzip.open(f, "rb") as g:
            for chunk in iter(lambda: g.read(1024 * 1024), b""):
                tail = (tail + chunk)[-4096:]
        return [] if DUMP_MARKER in tail else [f"{f.name} is incomplete (no completion marker)"]
    if f.name == "database.sqlite.gz":
        with tempfile.TemporaryDirectory(prefix="hrl-verify-") as tmp:
            db = Path(tmp) / "db.sqlite"
            with gzip.open(f, "rb") as g, db.open("wb") as out:
                shutil.copyfileobj(g, out)
            conn = sqlite3.connect(db)
            try:
                result = conn.execute("pragma integrity_check").fetchone()[0]
            finally:
                conn.close()
        return [] if result == "ok" else [f"{f.name} failed the SQLite integrity check: {result}"]
    if f.name == STORAGE_ARCHIVE:
        with tarfile.open(f, "r:gz") as tar:
            names = tar.getnames()
        bad = [n for n in names if not n.startswith("storage/") or ".." in Path(n).parts]
        expected = manifest.get("storage_files")
        problems = [f"{f.name} contains unexpected paths ({bad[0]})"] if bad else []
        if expected is not None and len(names) != expected:
            problems.append(f"{f.name} holds {len(names)} files but the manifest says {expected}")
        return problems
    return []


# ------------------------------------------------------------------ restore
def restore(path: Path, skip_db: bool = False, skip_storage: bool = False) -> list[str]:
    """Replace the database and storage folder with the backup's. Returns notes (e.g. where the old copies were set aside)."""
    problems = verify(path)
    if problems:
        raise BackupError("Refusing to restore: the backup is not intact: " + "; ".join(problems))
    manifest = json.loads((path / MANIFEST).read_text(encoding="utf-8"))
    url = _target()
    if not skip_db and manifest["engine"] != url.get_backend_name():
        raise BackupError(f"This backup is from a {manifest['engine']} database but the configured one is {url.get_backend_name()}.")
    stamp = _stamp()
    notes: list[str] = []
    if not skip_storage and (path / STORAGE_ARCHIVE).exists():
        aside = restore_storage(path / STORAGE_ARCHIVE, get_settings().storage_root, stamp)
        notes.append(f"Storage restored. The previous folder was kept as {aside}" if aside else "Storage restored.")
    if not skip_db:
        if url.get_backend_name() == "mysql":
            restore_mysql(url, path / "database.sql.gz")
            notes.append("Database restored (existing tables were replaced).")
        else:
            aside = restore_sqlite(url, path / "database.sqlite.gz", stamp)
            notes.append(f"Database restored. The previous file was kept as {aside}" if aside else "Database restored.")
    notes.append(f"Backup was made by version {manifest.get('app_version')} at schema {manifest['contents'].get('schema_revision')}. "
                 "If the code is newer, run: alembic upgrade head")
    return notes


# ------------------------------------------------------------------ command line
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.ops.backup", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="make a new backup")
    c.add_argument("--dir"), c.add_argument("--keep", type=int, help="afterwards, keep only the newest N backups")
    c.add_argument("--no-storage", action="store_true", help="database only (not recommended)")
    v = sub.add_parser("verify", help="check a backup is complete and undamaged")
    v.add_argument("backup")
    r = sub.add_parser("restore", help="replace the database and storage with a backup (destructive)")
    r.add_argument("backup"), r.add_argument("--yes", action="store_true", help="confirm that you want to overwrite the current data")
    r.add_argument("--skip-db", action="store_true"), r.add_argument("--skip-storage", action="store_true")
    ls = sub.add_parser("list", help="list the backups in the directory")
    ls.add_argument("--dir")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "create":
            made = create(_backup_dir(args.dir), keep=args.keep, include_storage=not args.no_storage)
            print(f"Backup created: {made}")
            return 0
        if args.cmd == "verify":
            problems = verify(Path(args.backup))
            for problem in problems:
                print(f"PROBLEM: {problem}", file=sys.stderr)
            print("OK: the backup is complete and undamaged." if not problems else f"{len(problems)} problem(s) found.")
            return 1 if problems else 0
        if args.cmd == "restore":
            if not args.yes:
                print(f"This will REPLACE the current database and storage folder with {args.backup}.\n"
                      "Stop the application first. Re-run with --yes to proceed.", file=sys.stderr)
                return 2
            for note in restore(Path(args.backup), args.skip_db, args.skip_storage):
                print(note)
            return 0
        found = backups(_backup_dir(args.dir))
        for folder in found:
            m = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
            size = sum(f["bytes"] for f in m["files"].values())
            schema = m["contents"].get("schema_revision")
            print(f"{folder.name}  {m['created_at'][:19]}  {size / 1024 / 1024:.1f} MB  {m['engine']}  schema {schema}")
        if not found:
            print("No backups found.")
        return 0
    except BackupError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
