"""Deployment rehearsal script (app.ops.preflight)."""
import json
import urllib.error
import zipfile
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.ops import preflight as pf


def by_title(findings, title):
    return next(f for f in findings if f.title == title)


def settings(**over):
    base = dict(
        jwt_secret_key="x" * 64, database_url="mysql+pymysql://u:realpw@127.0.0.1/hr", storage_path="/var/lib/hr-letters/storage",
        backup_dir="/var/backups/hr-letters", cors_origin_list=["https://hr.example.org"],
    )
    return SimpleNamespace(**{**base, **over})


# ------------------------------------------------------------------ configuration
def test_good_configuration_passes_every_check():
    out = pf.check_config(settings())
    assert [f.status for f in out] == [pf.PASS] * len(out)


def test_placeholders_and_weak_values_are_caught():
    out = pf.check_config(settings(jwt_secret_key="CHANGE-ME-generate-a-long-random-value", database_url="mysql+pymysql://u:CHANGE-ME@h/db"))
    assert by_title(out, "JWT_SECRET_KEY").status == pf.FAIL and by_title(out, "DATABASE_URL").status == pf.FAIL
    assert by_title(pf.check_config(settings(jwt_secret_key="a" * 40)), "JWT_SECRET_KEY").status == pf.WARN
    assert by_title(pf.check_config(settings(jwt_secret_key="short")), "JWT_SECRET_KEY").status == pf.FAIL


def test_development_leftovers_are_warnings():
    out = pf.check_config(settings(database_url="sqlite:///x.db", storage_path="../storage", backup_dir=None, cors_origin_list=["http://localhost:5173"]))
    assert {f.title: f.status for f in out if f.status != pf.PASS} == {
        "DATABASE_URL": pf.WARN, "STORAGE_PATH": pf.WARN, "BACKUP_DIR": pf.WARN, "CORS_ORIGINS": pf.WARN,
    }
    assert by_title(pf.check_config(settings(database_url="postgresql://x")), "DATABASE_URL").status == pf.FAIL


# ------------------------------------------------------------------ folders
def test_folder_checks(tmp_path, monkeypatch):
    assert pf.check_folder("Storage", "Storage", tmp_path)[0].status == pf.PASS
    missing = pf.check_folder("Storage", "Storage", tmp_path / "nope")[0]
    assert missing.status == pf.FAIL and "install -d" in missing.fix
    monkeypatch.setattr(pf, "_writable", lambda _p: "Permission denied")
    assert pf.check_folder("Storage", "Storage", tmp_path)[0].status == pf.FAIL
    monkeypatch.undo()
    monkeypatch.setattr(pf, "MIN_FREE_BYTES", 10**18)
    assert pf.check_folder("Storage", "Storage", tmp_path)[0].status == pf.WARN


def make_template(storage_root, name, fonts):
    folder = storage_root / "templates"
    folder.mkdir(parents=True, exist_ok=True)
    runs = "".join(f'<w:r><w:rPr><w:rFonts w:ascii="{f}" w:hAnsi="{f}"/></w:rPr></w:r>' for f in fonts)
    # a language tag must not be mistaken for a font
    xml = f'<w:document xmlns:w="x"><w:body>{runs}<w:lang w:eastAsia="en-US"/></w:body></w:document>'
    with zipfile.ZipFile(folder / name, "w") as z:
        z.writestr("word/document.xml", xml)


def test_template_files_and_fonts(tmp_path):
    assert pf.check_templates(tmp_path)[0].status == pf.WARN
    assert pf.check_fonts(tmp_path)[0].status == pf.SKIP
    make_template(tmp_path, "a.docx", ["Calibri", "Tahoma"])
    assert pf.check_templates(tmp_path)[0].status == pf.PASS
    assert pf.template_fonts(tmp_path) == {"Calibri", "Tahoma"}

    ok = pf.check_fonts(tmp_path, fonts=lambda: {"calibri", "tahoma", "liberation sans"})[0]
    assert ok.status == pf.PASS
    missing = pf.check_fonts(tmp_path, fonts=lambda: {"calibri"})[0]
    assert missing.status == pf.WARN and "Tahoma" in missing.detail and "Calibri" not in missing.detail
    assert pf.check_fonts(tmp_path, fonts=lambda: None)[0].status == pf.SKIP


# ------------------------------------------------------------------ database
def test_database_checks_on_the_test_database(client, admin):
    out = pf.check_database()
    assert by_title(out, "Connection").status == pf.PASS
    assert by_title(out, "MySQL-specific checks").status == pf.SKIP
    assert by_title(out, "Administrators").status == pf.WARN  # only the one admin


def test_no_administrator_is_a_failure(client):
    assert by_title(pf.check_database(), "Administrators").status == pf.FAIL


def test_mysql_version_parsing():
    assert pf._version_tuple("8.0.36-0ubuntu0.22.04.1") >= pf.MIN_MYSQL
    assert pf._version_tuple("8.0.15") < pf.MIN_MYSQL and pf._version_tuple("garbage") == ()


# ------------------------------------------------------------------ backups
def test_backup_tools_only_for_mysql(monkeypatch):
    assert pf.check_backup_tools("sqlite:///x")[0].status == pf.SKIP
    monkeypatch.setenv("MYSQLDUMP_BIN", "/definitely/not/here")
    monkeypatch.setenv("MYSQL_BIN", "/definitely/not/here")
    monkeypatch.setattr(pf.shutil, "which", lambda _n: None)
    assert {f.status for f in pf.check_backup_tools("mysql+pymysql://x")} == {pf.FAIL}


def test_backup_run_creates_and_verifies_then_cleans_up(client, admin, company, template):
    out = pf.check_backup_run()
    assert out[0].status == pf.PASS, out[0]


def test_latest_backup_states(tmp_path):
    assert pf.check_backup_recent(None)[0].status == pf.SKIP
    assert pf.check_backup_recent(str(tmp_path))[0].status == pf.WARN
    latest = tmp_path / "LATEST.json"

    def write(**kw):
        latest.write_text(json.dumps({"ok": True, "created_at": datetime.now(UTC).isoformat(), **kw}))
        return pf.check_backup_recent(str(tmp_path))[0]

    assert write().status == pf.PASS
    assert write(created_at=(datetime.now(UTC) - timedelta(hours=40)).isoformat()).status == pf.WARN
    failed = write(ok=False, error="disk full")
    assert failed.status == pf.FAIL and "disk full" in failed.detail
    latest.write_text("{broken")
    assert pf.check_backup_recent(str(tmp_path))[0].status == pf.WARN


# ------------------------------------------------------------------ PDF
def test_pdf_check(monkeypatch):
    from app.document_engine import pdf

    monkeypatch.setattr(pdf, "convert_docx_to_pdf", lambda _d, p: p.write_bytes(b"%PDF-1.4\n%%EOF\n"))
    assert pf.check_pdf()[0].status == pf.PASS

    def boom(_d, _p):
        raise pdf.PdfConversionError("LibreOffice (soffice) was not found.")

    monkeypatch.setattr(pdf, "convert_docx_to_pdf", boom)
    failed = pf.check_pdf()[0]
    assert failed.status == pf.FAIL and "not found" in failed.detail


# ------------------------------------------------------------------ systemd
def test_systemd_checks(tmp_path):
    good = "[Service]\nExecStart=/x/uvicorn app.main:app --workers 2 --proxy-headers --forwarded-allow-ips=127.0.0.1\n"
    states = {"hr-letters": "active", "hr-letters-backup.timer": "active"}

    def run(cmd):
        return "enabled" if cmd[1] == "is-enabled" else states.get(cmd[2], "inactive")

    assert pf.check_systemd(tmp_path, run)[0].status == pf.WARN  # unit file not installed
    (tmp_path / "hr-letters.service").write_text(good)
    assert {f.status for f in pf.check_systemd(tmp_path, run)} == {pf.PASS}

    (tmp_path / "hr-letters.service").write_text("[Service]\nExecStart=/x/uvicorn app.main:app\n")
    states["hr-letters-backup.timer"] = "inactive"
    out = pf.check_systemd(tmp_path, run)
    assert by_title(out, "Client address handling").status == pf.FAIL
    assert by_title(out, "hr-letters-backup.timer").status == pf.FAIL


# ------------------------------------------------------------------ public address
def fake_site(overrides=None):
    pages = {
        "/api/health": (200, {"strict-transport-security": "x", "x-content-type-options": "nosniff"}, '{"status":"ok"}'),
        "/api/docs": (404, {}, ""), "/api/openapi.json": (404, {}, ""),
        "/": (200, {"content-type": "text/html"}, "<html>"), "/admin/requests/1": (200, {"content-type": "text/html"}, "<html>"),
    }
    pages.update(overrides or {})

    def get(url, **kw):
        if url.startswith("http://") and kw.get("follow") is False:
            return 301, {}, ""
        return pages["/" + url.split("://", 1)[1].split("/", 1)[1]]

    return get


def test_a_correct_site_passes():
    out = pf.check_url("https://hr.example.org", get=fake_site(), cert=lambda _h, _p: 80)
    assert {f.status for f in out} == {pf.PASS}, [(f.title, f.status) for f in out if f.status != pf.PASS]


def test_site_problems_are_found():
    site = fake_site({"/api/docs": (200, {}, "<html>"), "/admin/requests/1": (404, {}, ""), "/api/health": (200, {}, '{"status":"ok"}')})
    out = pf.check_url("https://hr.example.org", get=site, cert=lambda _h, _p: 5)
    assert by_title(out, "/api/docs is not public").status == pf.WARN
    assert by_title(out, "Deep links and refresh work").status == pf.FAIL
    assert by_title(out, "HSTS header").status == pf.WARN
    assert by_title(out, "TLS certificate").status == pf.WARN


def test_unreachable_and_plain_http_sites():
    def down(_url, **_kw):
        raise urllib.error.URLError("connection refused")

    out = pf.check_url("https://hr.example.org", get=down)
    assert [f.status for f in out] == [pf.FAIL] and "refused" in out[0].detail
    assert by_title(pf.check_url("http://hr.example.org", get=down), "HTTPS").status == pf.FAIL
    assert pf.check_url("ftp://nope")[0].status == pf.FAIL
    assert by_title(pf.check_url("https://hr.example.org", get=fake_site({"/api/health": (502, {}, "Bad gateway")}), cert=lambda _h, _p: 80), "GET /api/health").status == pf.FAIL


# ------------------------------------------------------------------ running it
def test_run_reports_missing_environment(monkeypatch):
    import app.core.config as config

    def broken():
        raise ValueError("DATABASE_URL field required")

    monkeypatch.setattr(config, "get_settings", broken)
    out = pf.run()
    assert by_title(out, "Environment").status == pf.FAIL and "set -a" in by_title(out, "Environment").fix


def test_a_crashing_check_is_reported_not_raised():
    def crash():
        raise RuntimeError("boom")

    out = pf._guard(crash, "Area", "Thing")
    assert out[0].status == pf.FAIL and "boom" in out[0].detail


def test_full_run_on_the_test_environment(client, admin, monkeypatch):
    from app.document_engine import pdf

    monkeypatch.setattr(pdf, "convert_docx_to_pdf", lambda _d, p: p.write_bytes(b"%PDF-1.4\n%%EOF\n"))
    out = pf.run(backup_test=True)
    assert {f.area for f in out} >= {"System", "Configuration", "Storage", "Database", "Backups", "PDF", "Services", "Public address"}
    assert by_title(out, "Test backup").status == pf.PASS and by_title(out, "Web checks").status == pf.SKIP


def test_summary_and_exit_codes(capsys, monkeypatch):
    warn_only = [pf.Finding(pf.PASS, "A", "ok"), pf.Finding(pf.WARN, "A", "meh", fix="do it")]
    assert pf.summarize(warn_only) == ({"PASS": 1, "WARN": 1, "FAIL": 0, "SKIP": 0}, 0)
    assert pf.summarize(warn_only, strict=True)[1] == 1
    assert pf.summarize([*warn_only, pf.Finding(pf.FAIL, "A", "bad")])[1] == 1

    monkeypatch.setattr(pf, "run", lambda *_a: [pf.Finding(pf.FAIL, "Area", "Broken", "why", "how")])
    assert pf.main([]) == 1
    text = capsys.readouterr().out
    assert "[FAIL] Broken: why" in text and "-> how" in text and "NOT READY" in text and "127.0.0.1" in text

    monkeypatch.setattr(pf, "run", lambda *_a: [pf.Finding(pf.PASS, "Area", "Fine")])
    assert pf.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["exit_code"] == 0 and data["counts"]["PASS"] == 1 and data["findings"][0]["title"] == "Fine"
