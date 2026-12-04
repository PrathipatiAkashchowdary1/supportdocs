"""Backup / verify / restore tool, the backup health check, and the admin-only seed."""
import gzip
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.models import Company, LetterTemplate, User
from app.ops import backup
from app.services import health, storage

MYSQL_URL = make_url("mysql+pymysql://hruser:s3cret-pw@dbhost:3307/hr_letters?charset=utf8mb4")


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "backups"


@pytest.fixture(autouse=True)
def distinct_stamps(monkeypatch):
    """Backups are named by the second; tests make several, so give each its own stamp."""
    n = iter(range(1, 1000))
    monkeypatch.setattr(backup, "_stamp", lambda: f"20260101-{next(n):06d}")


def template_path(db, template) -> Path:
    return storage.safe_path(db.get(LetterTemplate, template["id"]).file_path)


# ------------------------------------------------------------------ SQLite round trip (the real data path)
def test_backup_verify_and_restore_round_trip(client, admin, company, template, db, folder):
    made = backup.create(folder)
    assert made.name.startswith("hrl-") and not list(folder.glob("*.partial"))
    manifest = json.loads((made / "manifest.json").read_text())
    assert manifest["engine"] == "sqlite" and manifest["storage_included"] is True and manifest["storage_files"] >= 1
    assert manifest["contents"]["users"] == 1 and manifest["contents"]["templates"] == 1
    assert set(manifest["files"]) == {"database.sqlite.gz", "storage.tar.gz"} and all(len(f["sha256"]) == 64 for f in manifest["files"].values())
    assert backup.verify(made) == []

    # disaster: the user, the company and the template file are all gone
    path = template_path(db, template)
    path.unlink()
    db.query(Company).delete()
    db.query(User).delete()
    db.commit()
    assert not path.exists()

    notes = backup.restore(made)
    assert any("previous file was kept" in n for n in notes) and any("Storage restored" in n for n in notes)
    from app.database.session import session_factory

    with session_factory()() as s:
        assert [u.username for u in s.scalars(select(User))] == ["admin"]
        assert s.scalars(select(Company)).one().name == "VividOne"
    assert path.exists() and path.read_bytes().startswith(b"PK")  # the DOCX is back, byte for byte a zip
    # nothing was destroyed on the way: the pre-restore copies are still there
    assert list(Path(get_settings().storage_root).parent.glob("*.pre-restore-*")) or list(get_settings().storage_root.parent.glob("*pre-restore*"))


def test_latest_status_and_retention(client, admin, folder):
    made = [backup.create(folder, keep=2) for _ in range(4)]
    kept = [p.name for p in backup.backups(folder)]
    assert kept == [made[2].name, made[3].name]  # the two newest
    (folder / "my-notes").mkdir()
    (folder / "hrl-not-a-backup").mkdir()  # looks similar but has no manifest: never touched
    backup.create(folder, keep=1)
    assert (folder / "my-notes").exists() and (folder / "hrl-not-a-backup").exists() and len(backup.backups(folder)) == 1
    latest = json.loads((folder / "LATEST.json").read_text())
    assert latest["ok"] is True and latest["name"] == backup.backups(folder)[0].name and latest["bytes"] > 0 and latest["error"] is None
    with pytest.raises(backup.BackupError):
        backup.prune(folder, 0)


def test_a_failed_backup_leaves_no_trace_and_says_so(client, admin, folder, monkeypatch):
    good = backup.create(folder)

    def boom(*_a):
        raise backup.BackupError("disk full")

    monkeypatch.setattr(backup, "dump_sqlite", boom)
    with pytest.raises(backup.BackupError, match="disk full"):
        backup.create(folder)
    assert not list(folder.glob("*.partial")) and [p.name for p in backup.backups(folder)] == [good.name]  # the good one is untouched
    latest = json.loads((folder / "LATEST.json").read_text())
    assert latest["ok"] is False and "disk full" in latest["error"]
    assert not (folder / ".backup.lock").exists()  # and the lock is released so tomorrow's run is not blocked


def test_only_one_backup_runs_at_a_time(client, admin, folder):
    folder.mkdir()
    (folder / ".backup.lock").write_text("123")
    with pytest.raises(backup.BackupError, match="Another backup is running"):
        backup.create(folder)
    old = datetime.now(UTC).timestamp() - 7 * 3600  # a lock left behind by a crash does not block forever
    import os

    os.utime(folder / ".backup.lock", (old, old))
    assert backup.create(folder).exists()


def test_verify_detects_damage(client, admin, company, template, folder):
    made = backup.create(folder)
    assert backup.verify(made) == []

    storage_file = made / "storage.tar.gz"
    original = storage_file.read_bytes()
    storage_file.write_bytes(original[:-10] + b"\x00" * 10)
    assert any("storage.tar.gz" in p and "checksum" in p for p in backup.verify(made))
    storage_file.write_bytes(original)

    (made / "database.sqlite.gz").unlink()
    assert any("database.sqlite.gz is missing" in p for p in backup.verify(made))

    (made / "manifest.json").unlink()
    assert backup.verify(made) == ["manifest.json is missing"]
    (made / "manifest.json").write_text("not json")
    assert backup.verify(made) == ["manifest.json is not valid"]


def test_a_truncated_database_file_is_caught_even_with_a_matching_manifest(client, admin, folder):
    """A checksum only proves the file is the one we wrote; the content check catches a dump that was already bad."""
    made = backup.create(folder)
    manifest = json.loads((made / "manifest.json").read_text())
    bad = made / "database.sqlite.gz"
    bad.write_bytes(gzip.compress(b"this is not a sqlite database at all"))
    manifest["files"]["database.sqlite.gz"] = {"bytes": bad.stat().st_size, "sha256": backup._sha256(bad)}
    (made / "manifest.json").write_text(json.dumps(manifest))
    assert any("database.sqlite.gz" in p for p in backup.verify(made))


def test_restore_refuses_a_damaged_backup_and_changes_nothing(client, admin, folder, db):
    made = backup.create(folder)
    (made / "storage.tar.gz").write_bytes(b"garbage")
    with pytest.raises(backup.BackupError, match="not intact"):
        backup.restore(made)
    assert db.scalars(select(User)).all()  # the live data is untouched


def test_restore_checks_the_database_type(client, admin, folder, monkeypatch):
    made = backup.create(folder)
    manifest = json.loads((made / "manifest.json").read_text())
    manifest["engine"] = "mysql"
    (made / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(backup.BackupError, match="mysql database but the configured one is sqlite"):
        backup.restore(made)


def test_storage_extraction_cannot_escape_its_folder(client, tmp_path):
    import io
    import tarfile

    evil = tmp_path / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        data = b"x"
        info = tarfile.TarInfo("storage/../../outside.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(Exception):  # noqa: B017 - the 'data' filter rejects it; the exact error type is the library's
        backup.restore_storage(evil, root, "x")
    assert not (tmp_path / "outside.txt").exists()


# ------------------------------------------------------------------ MySQL path (with stand-in client programs)
STUB_DUMP = '''
import json, os, sys
json.dump({"argv": sys.argv[1:], "pwd": os.environ.get("MYSQL_PWD")}, open(os.environ["STUB_OUT"] + ".dump.json", "w"))
sys.stdout.write("-- MySQL dump\\nCREATE TABLE letters (id int);\\nINSERT INTO letters VALUES (1);\\n")
if os.environ.get("STUB_TRUNCATE") != "1":
    sys.stdout.write("-- Dump completed on 2026-01-01\\n")
'''
STUB_MYSQL = '''
import json, os, sys
open(os.environ["STUB_OUT"] + ".sql", "wb").write(sys.stdin.buffer.read())
json.dump({"argv": sys.argv[1:], "pwd": os.environ.get("MYSQL_PWD")}, open(os.environ["STUB_OUT"] + ".mysql.json", "w"))
sys.exit(int(os.environ.get("STUB_FAIL", "0")))
'''


@pytest.fixture
def fake_mysql(tmp_path, monkeypatch):
    (tmp_path / "dump.py").write_text(STUB_DUMP)
    (tmp_path / "mysql.py").write_text(STUB_MYSQL)
    monkeypatch.setenv("STUB_OUT", str(tmp_path / "stub"))
    monkeypatch.setattr(backup, "_target", lambda: MYSQL_URL)
    monkeypatch.setattr(backup, "_tool", lambda name: [sys.executable, str(tmp_path / ("dump.py" if name == "mysqldump" else "mysql.py"))])
    monkeypatch.setattr(backup, "_db_facts", lambda: {"schema_revision": "0012", "users": 3})
    return tmp_path


def test_mysql_dump_arguments_and_password_handling(client, admin, folder, fake_mysql):
    made = backup.create(folder, include_storage=False)
    call = json.loads((fake_mysql / "stub.dump.json").read_text())
    argv = call["argv"]
    for flag in ("--single-transaction", "--hex-blob", "--quick", "--default-character-set=utf8mb4", "--host=dbhost", "--port=3307", "--user=hruser"):
        assert flag in argv, flag
    assert argv[-1] == "hr_letters"  # the database name comes last
    assert "s3cret-pw" not in " ".join(argv) and call["pwd"] == "s3cret-pw"  # the password is only ever in the environment
    assert backup.verify(made) == []
    assert json.loads((made / "manifest.json").read_text())["engine"] == "mysql"
    assert b"CREATE TABLE letters" in gzip.decompress((made / "database.sql.gz").read_bytes())


def test_an_incomplete_mysql_dump_is_rejected(client, admin, folder, fake_mysql, monkeypatch):
    monkeypatch.setenv("STUB_TRUNCATE", "1")
    with pytest.raises(backup.BackupError, match="incomplete"):
        backup.create(folder, include_storage=False)
    assert backup.backups(folder) == [] and json.loads((folder / "LATEST.json").read_text())["ok"] is False


def test_mysql_restore_streams_the_dump_to_the_client(client, admin, folder, fake_mysql):
    made = backup.create(folder, include_storage=False)
    notes = backup.restore(made, skip_storage=True)
    call = json.loads((fake_mysql / "stub.mysql.json").read_text())
    assert call["argv"][-1] == "hr_letters" and "--host=dbhost" in call["argv"] and "s3cret-pw" not in " ".join(call["argv"])
    assert call["pwd"] == "s3cret-pw"
    assert b"INSERT INTO letters VALUES (1);" in (fake_mysql / "stub.sql").read_bytes()
    assert any("tables were replaced" in n for n in notes) and any("alembic upgrade head" in n for n in notes)


def test_mysql_restore_failure_is_reported(client, admin, folder, fake_mysql, monkeypatch):
    made = backup.create(folder, include_storage=False)
    monkeypatch.setenv("STUB_FAIL", "3")
    with pytest.raises(backup.BackupError, match="mysql failed while restoring"):
        backup.restore(made, skip_storage=True)


def test_missing_mysql_client_gives_a_helpful_message(client, admin, folder, monkeypatch):
    monkeypatch.setattr(backup, "_target", lambda: MYSQL_URL)
    monkeypatch.setattr(backup, "_tool", lambda name: ["definitely-not-installed-xyz"])
    with pytest.raises(backup.BackupError, match="Install the MySQL client tools"):
        backup.create(folder)


# ------------------------------------------------------------------ command line
def test_cli(client, admin, folder, capsys, monkeypatch):
    assert backup.main(["create", "--dir", str(folder)]) == 0
    made = backup.backups(folder)[0]
    assert backup.main(["list", "--dir", str(folder)]) == 0 and made.name in capsys.readouterr().out
    assert backup.main(["verify", str(made)]) == 0
    # restoring is destructive, so it does nothing without --yes
    assert backup.main(["restore", str(made)]) == 2 and "Re-run with --yes" in capsys.readouterr().err
    (made / "storage.tar.gz").write_bytes(b"x")
    assert backup.main(["verify", str(made)]) == 1 and "PROBLEM" in capsys.readouterr().err
    monkeypatch.setattr(get_settings(), "backup_dir", None)
    assert backup.main(["create"]) == 1 and "BACKUP_DIR" in capsys.readouterr().err


# ------------------------------------------------------------------ health check
def set_backup_dir(monkeypatch, path):
    monkeypatch.setattr(get_settings(), "backup_dir", None if path is None else str(path))


def check(client, admin):
    return next(c for c in client.get("/api/system/health", headers=admin).json()["checks"] if c["id"] == "backups")


def write_latest(folder: Path, hours_ago: float, ok: bool = True, error: str | None = None):
    folder.mkdir(parents=True, exist_ok=True)
    when = (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()
    (folder / "LATEST.json").write_text(json.dumps({"ok": ok, "created_at": when, "name": "hrl-x", "bytes": 5 * 1024 * 1024,
                                                    "duration_seconds": 4.2, "engine": "mysql", "error": error}))


def test_backup_health_check(client, admin, folder, monkeypatch):
    set_backup_dir(monkeypatch, None)
    c = check(client, admin)
    assert c["status"] == "unknown" and "BACKUP_DIR" in c["detail"]  # never counts against a dev environment

    set_backup_dir(monkeypatch, folder)
    assert check(client, admin)["status"] == "warn" and "No backup has run yet" in check(client, admin)["headline"]
    write_latest(folder, 2)
    c = check(client, admin)
    assert c["status"] == "ok" and "2 h ago" in c["headline"] and "5.0 MB" in c["detail"]
    write_latest(folder, 30)
    assert check(client, admin)["status"] == "warn"
    write_latest(folder, 100)
    assert check(client, admin)["status"] == "fail"
    write_latest(folder, 1, ok=False, error="mysqldump failed (exit 2): access denied")
    c = check(client, admin)
    assert c["status"] == "fail" and c["headline"] == "The last backup failed" and "access denied" in c["detail"]
    (folder / "LATEST.json").write_text("{not json")
    assert check(client, admin)["status"] == "fail"


def test_a_real_backup_makes_the_health_check_green(client, admin, folder, monkeypatch):
    set_backup_dir(monkeypatch, folder)
    backup.create(folder)
    assert check(client, admin)["status"] == "ok"
    assert health.BACKUP_WARN_HOURS == 26  # daily backup + slack


# ------------------------------------------------------------------ first-run admin
def test_seed_admin_only_creates_just_the_admin(client, db, monkeypatch, tmp_path):
    from app.seed import seed

    db.query(User).delete()
    db.commit()
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "A-long-first-password-1")
    seed(tmp_path, demo=True, admin_only=True)  # admin-only wins over --demo
    seed(tmp_path, demo=False, admin_only=True)  # and re-running is harmless
    db.expire_all()
    assert [(u.username, u.role.value) for u in db.scalars(select(User))] == [("admin", "ADMIN")]
    assert db.scalars(select(Company)).all() == []  # no legacy companies, no templates
