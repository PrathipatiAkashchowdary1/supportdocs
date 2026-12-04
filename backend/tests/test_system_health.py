"""System health dashboard: every check's thresholds, PDF job recording (including failures), and trends."""
import json
from datetime import UTC, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text, update

from app.document_engine.pdf import PdfConversionError
from app.models import Letter, LetterRequest, PdfJob, Role, User
from app.services import documents, health, storage
from tests.conftest import make_user
from tests.test_documents import _setup_request

GB = 1024**3


@pytest.fixture(autouse=True)
def stable_environment(monkeypatch):
    """Pin what depends on the machine running the tests: where LibreOffice is, and how much disk is free."""
    monkeypatch.setattr(health, "_find_soffice", lambda: "/usr/bin/soffice")
    monkeypatch.setattr(health.shutil, "disk_usage", lambda _p: SimpleNamespace(total=100 * GB, used=40 * GB, free=60 * GB))


def get(client, h, path="/api/system/health", **params):
    r = client.get(path, headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def check(client, h, cid):
    return next(c for c in get(client, h)["checks"] if c["id"] == cid)


def fake_pdf(monkeypatch):
    def convert(_docx: Path, pdf: Path) -> None:
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", convert)


def failing_pdf(monkeypatch, message="soffice crashed"):
    def convert(_docx: Path, _pdf: Path) -> None:
        raise PdfConversionError(message)

    monkeypatch.setattr(documents, "convert_docx_to_pdf", convert)


def approved_request(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    client.post(f"/api/letter-requests/{req['id']}/approve", headers=admin)
    return req["id"]


# ------------------------------------------------------------------ overview
def test_admin_only(client, admin, cons_a, user_a):
    for h in (cons_a, user_a):
        assert client.get("/api/system/health", headers=h).status_code == 403
        assert client.get("/api/system/trends", headers=h).status_code == 403
    assert client.get("/api/system/health").status_code == 401


def test_overview_shape_and_no_secrets(client, admin):
    d = get(client, admin)
    assert d["status"] in ("ok", "warn", "fail") and sum(d["counts"].values()) == len(d["checks"])
    assert {c["id"] for c in d["checks"]} == {
        "database", "migrations", "storage", "backups", "pdf", "templates", "documents", "review_backlog", "generation_backlog",
        "failed_signins", "stale_accounts", "admins",
    }
    assert {c["status"] for c in d["checks"]} <= {"ok", "warn", "fail", "unknown"}
    assert d["app"]["version"] and d["app"]["uptime_seconds"] >= 0
    blob = json.dumps(d).lower()
    assert "test-secret-key" not in blob and "sqlite:///" not in blob


def test_healthy_system_is_ok_and_unknown_never_counts_against_it(client, admin, db):
    make_user(db, "admin2", Role.ADMIN)
    d = get(client, admin)
    assert check(client, admin, "migrations")["status"] == "unknown"  # no alembic table in the test database
    # two checks cannot be judged here: migrations (no Alembic table) and backups (not monitored in a test environment)
    assert d["status"] == "ok" and d["counts"]["unknown"] == 2 and d["counts"]["fail"] == 0 and d["counts"]["warn"] == 0


def test_one_broken_check_does_not_hide_the_others(client, admin, monkeypatch):
    def boom(_db):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(health, "_templates", boom)
    d = get(client, admin)
    broken = next(c for c in d["checks"] if c["id"] == "templates")
    assert broken["status"] == "fail" and "disk on fire" in broken["detail"]
    assert d["status"] == "fail" and len(d["checks"]) == 12


# ------------------------------------------------------------------ platform
def test_disk_thresholds(client, admin, monkeypatch, tmp_path):
    monkeypatch.setattr(health.storage, "storage_root", lambda: tmp_path)  # an existing folder, so free space is actually judged

    def free(fraction):
        total = 1000 * GB
        monkeypatch.setattr(health.shutil, "disk_usage", lambda _p: SimpleNamespace(total=total, used=0, free=int(total * fraction)))
        return check(client, admin, "storage")["status"]

    assert (free(0.50), free(0.10), free(0.02)) == ("ok", "warn", "fail")
    # on a small disk the absolute floors matter even when the percentage alone would pass
    monkeypatch.setattr(health.shutil, "disk_usage", lambda _p: SimpleNamespace(total=10 * GB, used=0, free=int(1.5 * GB)))
    assert check(client, admin, "storage")["status"] == "warn"  # 15% free, but under 2 GB
    monkeypatch.setattr(health.shutil, "disk_usage", lambda _p: SimpleNamespace(total=6 * GB, used=0, free=450 * 1024**2))
    assert check(client, admin, "storage")["status"] == "fail"  # 7.5% free, but under 500 MB


def test_storage_folder_not_created_yet_is_fine_but_uncreatable_is_not(client, admin, tmp_path, monkeypatch):
    monkeypatch.setattr(health.storage, "storage_root", lambda: tmp_path / "later")
    c = check(client, admin, "storage")
    assert c["status"] == "ok" and c["headline"] == "Not created yet"  # a fresh install is not "broken"
    monkeypatch.setattr(health.storage, "storage_root", lambda: tmp_path / "no" / "such" / "parent")
    assert check(client, admin, "storage")["status"] == "fail"


def test_schema_drift_is_detected(client, admin, db):
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(health.BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(health.BACKEND_DIR / "alembic"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    db.execute(text("create table alembic_version (version_num varchar(32) not null)"))
    db.execute(text("insert into alembic_version values (:v)"), {"v": head})
    db.commit()
    assert check(client, admin, "migrations")["status"] == "ok"
    db.execute(text("update alembic_version set version_num = '0001'"))
    db.commit()
    c = check(client, admin, "migrations")
    assert c["status"] == "fail" and "alembic upgrade head" in c["detail"] and c["current"] == "0001" and c["head"] == head
    db.execute(text("drop table alembic_version"))
    db.commit()


# ------------------------------------------------------------------ documents
def test_conversions_are_recorded_with_duration(client, admin, cons_a, company, template, db, monkeypatch):
    fake_pdf(monkeypatch)
    rid = approved_request(client, admin, cons_a, company, template)
    assert client.post(f"/api/letter-requests/{rid}/generate", headers=admin).status_code == 201
    client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={})
    jobs = db.scalars(select(PdfJob).order_by(PdfJob.id)).all()
    assert [(j.kind, j.ok) for j in jobs] == [("letter", True), ("preview", True)] and all(j.duration_ms >= 0 for j in jobs)
    c = check(client, admin, "pdf")
    assert c["status"] == "ok" and (c["runs"], c["failures"]) == (2, 0) and c["p50_ms"] is not None and c["last_failure"] is None


def test_a_failed_conversion_is_recorded_even_though_the_request_rolls_back(client, admin, cons_a, company, template, db, monkeypatch):
    failing_pdf(monkeypatch, "soffice crashed")
    rid = approved_request(client, admin, cons_a, company, template)
    r = client.post(f"/api/letter-requests/{rid}/generate", headers=admin)
    assert r.status_code == 502 and r.json()["error"]["code"] == "PDF_CONVERSION_FAILED"
    assert client.get(f"/api/letter-requests/{rid}", headers=admin).json()["status"] == "APPROVED"  # nothing half-done
    assert db.scalars(select(Letter)).all() == []
    job = db.scalars(select(PdfJob)).one()
    assert (job.kind, job.ok) == ("letter", False) and "soffice crashed" in job.error  # but the failure itself is on record


def test_pdf_status_thresholds(client, admin, cons_a, company, template, db, monkeypatch):
    def add(ok, ms=100, error=None):
        db.add(PdfJob(kind="letter", ok=ok, duration_ms=ms, error=error))
        db.commit()

    for _ in range(3):
        add(True)
    assert check(client, admin, "pdf")["status"] == "ok"
    add(False, 5, "one hiccup")  # 1 of 4 = 25% > 10%
    c = check(client, admin, "pdf")
    assert c["status"] == "warn" and "1 of 4" in c["headline"] and c["last_failure"]["error"] == "one hiccup"
    add(False, 5, "again")
    add(False, 5, "and again")  # the latest three all failed
    c = check(client, admin, "pdf")
    assert c["status"] == "fail" and "last 3" in c["headline"] and c["last_failure"]["error"] == "and again"
    add(True)  # recovery resets the streak (back to warn on the failure rate, no longer fail)
    assert check(client, admin, "pdf")["status"] == "warn"


def test_slow_conversions_warn_and_old_ones_are_ignored(client, admin, db):
    db.add_all([PdfJob(kind="letter", ok=True, duration_ms=90_000) for _ in range(3)])
    db.commit()
    c = check(client, admin, "pdf")
    assert c["status"] == "warn" and "Slow" in c["headline"] and c["p95_ms"] == 90_000
    db.execute(update(PdfJob).values(created_at=datetime.now(UTC) - timedelta(days=2)))
    db.commit()
    c = check(client, admin, "pdf")
    assert c["status"] == "ok" and c["runs"] == 0  # only the last 24 hours count


def test_missing_libreoffice_fails(client, admin, monkeypatch):
    def gone():
        raise PdfConversionError("LibreOffice (soffice) was not found.")

    monkeypatch.setattr(health, "_find_soffice", gone)
    c = check(client, admin, "pdf")
    assert c["status"] == "fail" and "not found" in c["headline"]


def test_missing_template_file_fails_and_names_it(client, admin, template):
    assert check(client, admin, "templates")["status"] == "ok"
    from app.database.session import session_factory
    from app.models import LetterTemplate

    with session_factory()() as s:
        path = storage.safe_path(s.get(LetterTemplate, template["id"]).file_path)
    path.unlink()
    c = check(client, admin, "templates")
    assert c["status"] == "fail" and c["missing"] == ["Experience Letter v1"] and "Experience Letter v1" in c["detail"]


def test_document_integrity(client, admin, cons_a, company, template, db, monkeypatch):
    fake_pdf(monkeypatch)
    rid = approved_request(client, admin, cons_a, company, template)
    letter_id = client.post(f"/api/letter-requests/{rid}/generate", headers=admin).json()["id"]
    assert check(client, admin, "documents")["status"] == "ok"
    db.execute(update(Letter).where(Letter.id == letter_id).values(pdf_data=b"%PDF-" + b"0" * (health.TRUNCATED_PDF_BYTES - 5)))
    db.commit()
    c = check(client, admin, "documents")
    assert c["status"] == "warn" and c["truncated"] == 1  # exactly the MySQL BLOB limit
    db.execute(update(Letter).where(Letter.id == letter_id).values(pdf_data=None, file_path=None))
    db.commit()
    c = check(client, admin, "documents")
    assert c["status"] == "fail" and c["missing"] == 1


# ------------------------------------------------------------------ workload
def test_backlog_age_thresholds(client, admin, cons_a, company, template, db):
    def age(rid, hours, col):
        db.execute(update(LetterRequest).where(LetterRequest.id == rid).values({col: datetime.now(UTC) - timedelta(hours=hours)}))
        db.commit()

    assert check(client, admin, "review_backlog")["status"] == "ok" and check(client, admin, "review_backlog")["count"] == 0
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    rid = req["id"]
    age(rid, 5, "requested_at")
    assert check(client, admin, "review_backlog")["status"] == "ok"
    age(rid, 60, "requested_at")
    assert check(client, admin, "review_backlog")["status"] == "warn"
    age(rid, 24 * 8, "requested_at")
    c = check(client, admin, "review_backlog")
    assert c["status"] == "fail" and c["count"] == 1 and c["oldest_hours"] >= 192
    assert c["headline"] == "1 request waiting for review"  # singular for one, plural otherwise

    client.post(f"/api/letter-requests/{rid}/approve", headers=admin)  # moves from "review" to "approved, not generated"
    assert check(client, admin, "review_backlog")["count"] == 0
    assert check(client, admin, "generation_backlog")["status"] == "ok"
    age(rid, 30, "updated_at")
    assert check(client, admin, "generation_backlog")["status"] == "warn"
    age(rid, 80, "updated_at")
    assert check(client, admin, "generation_backlog")["status"] == "fail"


# ------------------------------------------------------------------ security
def test_failed_signin_thresholds(client, admin):
    assert check(client, admin, "failed_signins")["status"] == "ok"
    for i in range(12):
        client.post("/api/auth/login", json={"username": f"guess{i % 3}", "password": "nope"})
    c = check(client, admin, "failed_signins")
    assert c["status"] == "warn" and c["count"] == 12 and c["names"] == 3
    for _ in range(40):
        client.post("/api/auth/login", json={"username": "guess9", "password": "nope"})
    assert check(client, admin, "failed_signins")["status"] == "fail"


def test_accounts_and_admin_count(client, admin, db):
    assert check(client, admin, "admins")["status"] == "warn" and check(client, admin, "admins")["count"] == 1
    make_user(db, "admin2", Role.ADMIN)
    assert check(client, admin, "admins")["status"] == "ok"

    u = make_user(db, "slowpoke", Role.USER, must_change=True)
    assert check(client, admin, "stale_accounts")["status"] == "ok"  # created just now
    db.execute(update(User).where(User.id == u.id).values(created_at=datetime.now(UTC) - timedelta(days=10)))
    db.commit()
    c = check(client, admin, "stale_accounts")
    assert c["status"] == "warn" and c["count"] == 1
    db.execute(update(User).where(User.id == u.id).values(is_active=False))  # disabled accounts are not "waiting"
    db.commit()
    assert check(client, admin, "stale_accounts")["status"] == "ok"


# ------------------------------------------------------------------ trends
def test_trends_count_by_day(client, admin, cons_a, company, template, db, monkeypatch):
    fake_pdf(monkeypatch)
    rid = approved_request(client, admin, cons_a, company, template)
    client.post(f"/api/letter-requests/{rid}/generate", headers=admin)
    client.post("/api/auth/login", json={"username": "nobody", "password": "x"})
    db.add(PdfJob(kind="letter", ok=False, duration_ms=1, error="x", created_at=datetime.now(UTC) - timedelta(days=2)))
    db.commit()

    d = get(client, admin, "/api/system/trends", days=7)
    assert len(d["days"]) == 7 and all(len(v) == 7 for v in d["series"].values())
    assert d["series"]["requests"][-1] == 1 and d["series"]["documents"][-1] == 1 and d["series"]["failed_signins"][-1] == 1
    assert d["series"]["pdf_failures"][-3] == 1 and sum(d["series"]["pdf_failures"]) == 1  # two days ago
    assert get(client, admin, "/api/system/trends")["days"].__len__() == 14  # default window


def test_trend_days_follow_the_viewers_time_zone(client, admin, db):
    # yesterday 23:30 UTC: still "yesterday" in UTC, but already today at 05:00 in India (UTC+5:30)
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    db.add(PdfJob(kind="letter", ok=False, duration_ms=1, error="x", created_at=datetime.combine(yesterday, dtime(23, 30), tzinfo=UTC)))
    db.commit()
    in_utc = get(client, admin, "/api/system/trends", days=7, tz_offset=0)
    in_ist = get(client, admin, "/api/system/trends", days=7, tz_offset=330)
    assert in_utc["series"]["pdf_failures"][in_utc["days"].index(yesterday.isoformat())] == 1
    local_day = (datetime.combine(yesterday, dtime(23, 30)) + timedelta(minutes=330)).date().isoformat()
    assert local_day != yesterday.isoformat()
    assert in_ist["series"]["pdf_failures"][in_ist["days"].index(local_day)] == 1 and sum(in_ist["series"]["pdf_failures"]) == 1


def test_trend_parameters_are_bounded(client, admin):
    for params in ({"days": 3}, {"days": 100}, {"tz_offset": 5000}):
        assert client.get("/api/system/trends", headers=admin, params=params).status_code == 422


def test_selftest_conversions_are_recorded_too(client, admin, db, monkeypatch):
    fake_pdf(monkeypatch)
    assert client.post("/api/settings/system/test-pdf", headers=admin).json()["ok"] is True
    assert [(j.kind, j.ok) for j in db.scalars(select(PdfJob))] == [("selftest", True)]
