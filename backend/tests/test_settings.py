"""Admin settings: storage/validation/permissions, and proof that each setting really changes server behavior."""
import json
from datetime import date
from pathlib import Path

from tests.conftest import docx_bytes
from tests.test_documents import _setup_request

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
URL = "/api/settings"


def put(client, h, **values):
    return client.put(URL, headers=h, json={"values": {k.replace("__", "."): v for k, v in values.items()}})


def _fake_pdf(monkeypatch, seen: list[str] | None = None):
    from docx import Document

    from app.services import documents

    def fake_convert(docx: Path, pdf: Path) -> None:
        if seen is not None:
            seen.append("\n".join(p.text for p in Document(str(docx)).paragraphs))
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)


# ------------------------------------------------------------------ storage, validation, permissions
def test_defaults_and_permissions(client, admin, cons_a, user_a):
    r = client.get(URL, headers=admin).json()
    assert r["values"] == r["defaults"] and r["values"]["documents.salary_base_pct"] == 50
    assert [o["value"] for o in r["options"]["date_formats"]][0] == "%d-%m-%Y" and r["updated"] == {}
    for h in (cons_a, user_a):
        assert client.get(URL, headers=h).status_code == 403
        assert put(client, h, requests__block_incomplete=True).status_code == 403
        assert client.get(f"{URL}/system", headers=h).status_code == 403
        assert client.post(f"{URL}/system/test-pdf", headers=h).status_code == 403
    assert client.get(URL).status_code == 401


def test_update_persists_is_partial_and_audited(client, admin):
    r = put(client, admin, notifications__coalesce_minutes=30)
    assert r.status_code == 200
    body = r.json()
    assert body["values"]["notifications.coalesce_minutes"] == 30 and body["values"]["documents.date_format"] == "%d-%m-%Y"
    assert body["updated"]["notifications.coalesce_minutes"]["by"] == "admin"
    assert client.get(URL, headers=admin).json()["values"]["notifications.coalesce_minutes"] == 30

    logs = client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]
    assert [x["action"] for x in logs].count("SETTINGS_UPDATED") == 1
    # saving the same value again is not a change, so nothing more is logged
    put(client, admin, notifications__coalesce_minutes=30)
    logs = client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]
    assert [x["action"] for x in logs].count("SETTINGS_UPDATED") == 1


def test_invalid_values_are_refused_with_per_key_messages_and_nothing_is_saved(client, admin):
    cases = {
        "nope.key": 1,
        "documents.date_format": "%Y%m%d",
        "documents.salary_base_pct": 150,
        "documents.net_monthly_deduction": -1,
        "payslips.holidays": ["13-45"],
        "requests.block_incomplete": "yes",
        "notifications.coalesce_minutes": -5,
    }
    for key, bad in cases.items():
        r = client.put(URL, headers=admin, json={"values": {key: bad}})
        assert r.status_code == 422 and key in r.json()["error"]["details"], (key, r.text)
    for bad_holidays in ("01-26", ["1-26"], ["02-30"], [5], [f"01-{d:02d}" for d in range(1, 32)] * 3):
        assert client.put(URL, headers=admin, json={"values": {"payslips.holidays": bad_holidays}}).status_code == 422
    # one valid + one invalid value: all or nothing
    r = client.put(URL, headers=admin, json={"values": {"notifications.coalesce_minutes": 5, "documents.date_format": "bad"}})
    assert r.status_code == 422
    assert client.get(URL, headers=admin).json()["values"]["notifications.coalesce_minutes"] == 10


def test_salary_split_must_add_up_to_100(client, admin):
    r = put(client, admin, documents__salary_base_pct=60)  # 60 + 20 + 30
    assert r.status_code == 422 and "100%" in r.json()["error"]["details"]["documents.salary_base_pct"]
    ok = put(client, admin, documents__salary_base_pct=40, documents__salary_hra_pct=30, documents__salary_other_pct=30)
    assert ok.status_code == 200 and ok.json()["values"]["documents.salary_hra_pct"] == 30


def test_public_settings_expose_only_what_the_ui_needs(client, admin, cons_a):
    put(client, admin, requests__block_incomplete=True, payslips__holidays=["12-25", "01-01"])
    r = client.get(f"{URL}/public", headers=cons_a).json()
    assert r == {"block_incomplete_requests": True, "payslip_holidays": ["01-01", "12-25"]}
    assert client.get(f"{URL}/public").status_code == 401


# ------------------------------------------------------------------ each setting changes behavior
def test_date_format_changes_generated_documents(client, admin, template, monkeypatch):
    seen: list[str] = []
    _fake_pdf(monkeypatch, seen)
    client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={})
    assert date.today().strftime("%d-%m-%Y") in seen[-1]
    assert put(client, admin, documents__date_format="%d %B %Y").status_code == 200
    client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={})
    assert date.today().strftime("%d %B %Y") in seen[-1] and date.today().strftime("%d-%m-%Y") not in seen[-1]


def test_salary_breakdown_follows_settings(client, admin):
    from app.document_engine.context import build_context, sample_records
    from app.models import Company

    emp, term, _ = sample_records()  # salary 600000
    company = Company(name="X", code="X")
    default = build_context(emp, term, company, date.today(), "N", None)
    assert (default["base_annum"], default["hra_annum"], default["other_annum"]) == ("300000.00", "120000.00", "180000.00")
    assert default["net_monthly"] == "49800.00"

    put(client, admin, documents__salary_base_pct=40, documents__salary_hra_pct=30, documents__salary_other_pct=30,
        documents__net_monthly_deduction=500)
    custom = build_context(emp, term, company, date.today(), "N", None)
    assert (custom["base_annum"], custom["hra_annum"], custom["base_monthly"]) == ("240000.00", "180000.00", "20000.00")
    assert custom["net_monthly"] == "49500.00" and custom["total_monthly"] == "50000.00"


def test_holidays_change_payslip_working_days(client, admin):
    from app.services.payslips import month_working_days

    assert month_working_days(2026, 1) == 21  # 26 Jan is a weekday holiday by default
    put(client, admin, payslips__holidays=["01-26", "01-14"])  # 14 Jan 2026 is a Wednesday
    assert month_working_days(2026, 1) == 20
    put(client, admin, payslips__holidays=[])
    assert month_working_days(2026, 1) == 22
    put(client, admin, payslips__holidays=["02-29"])  # does not exist in 2026: ignored, not an error
    assert month_working_days(2026, 2) == 20


def _term_without_dates(client, owner, admin, company):
    eid = client.post("/api/employees", headers=owner, json={"full_name": "Asha Rao"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=owner, json={"designation": "Dev"}).json()["id"]
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"], "employee_code": "E1"})
    return {"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}


def test_blocking_incomplete_requests_is_enforced_on_the_server(client, admin, cons_a, company, template):
    item = _term_without_dates(client, cons_a, admin, company)
    assert client.post("/api/letter-requests", headers=cons_a, json=item).status_code == 201  # default: allowed

    put(client, admin, requests__block_incomplete=True)
    r = client.post("/api/letter-requests", headers=cons_a, json=item)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INCOMPLETE_INFORMATION"
    assert r.json()["error"]["details"] == ["joining_date", "leaving_date"]
    # bulk: reported per item, nothing created
    bulk = client.post("/api/letter-requests/bulk", headers=cons_a, json={"items": [item]})
    assert bulk.status_code == 422 and bulk.json()["error"]["code"] == "BULK_ALL_FAILED"
    # the wizard's check tells the UI the policy is on
    assert client.post("/api/letter-requests/check", headers=cons_a, json={"items": [item]}).json()["block_incomplete"] is True
    # admins are exempt, and once the owner completes the data the request goes through
    assert client.post("/api/letter-requests", headers=admin, json=item).status_code == 201
    client.patch(f"/api/employees/{item['employee_id']}/terms/{item['employee_term_id']}", headers=cons_a,
                 json={"joining_date": "2025-01-01", "leaving_date": "2025-12-31"})
    assert client.post("/api/letter-requests", headers=cons_a, json=item).status_code == 201


def test_blocking_ignores_gaps_only_an_admin_can_fix(client, admin, cons_a, company):
    t = client.post("/api/templates", headers=admin, data={"name": "Exp ID", "letter_type": "Experience Letter", "company_id": company["id"]},
                    files={"file": ("e.docx", docx_bytes(extra="{{EMP_ID}}"), DOCX)})
    assert t.status_code == 201
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "No Code"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a,
                      json={"designation": "Dev", "joining_date": "2025-01-01", "leaving_date": "2025-12-31"}).json()["id"]
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"]})
    # setting the company assigns an Employee ID automatically; clear it to leave a gap only an admin can fill
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"employee_code": None})
    put(client, admin, requests__block_incomplete=True)
    item = {"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}
    assert client.post("/api/letter-requests/check", headers=cons_a, json={"items": [item]}).json()["results"][0]["ok"] is False
    assert client.post("/api/letter-requests", headers=cons_a, json=item).status_code == 201  # Employee ID is the admin's job


def test_blocking_cannot_judge_before_a_company_is_assigned(client, admin, cons_a, template):
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Unassigned"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Dev"}).json()["id"]
    put(client, admin, requests__block_incomplete=True)
    item = {"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}
    assert client.post("/api/letter-requests", headers=cons_a, json=item).status_code == 201


def test_notification_collapse_window_is_configurable(client, admin, cons_a):
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Asha"}).json()["id"]
    client.post("/api/notifications/read-all", headers=admin)
    put(client, admin, notifications__coalesce_minutes=0)  # 0 = never collapse
    client.patch(f"/api/employees/{eid}", headers=cons_a, json={"phone": "1"})
    client.patch(f"/api/employees/{eid}", headers=cons_a, json={"phone": "2"})
    unread = [n["title"] for n in client.get("/api/notifications", headers=admin, params={"unread_only": True}).json()["items"]]
    assert unread.count("Employee updated") == 2


# ------------------------------------------------------------------ system status
def test_system_status_has_no_secrets(client, admin, company, template):
    r = client.get(f"{URL}/system", headers=admin)
    assert r.status_code == 200
    d = r.json()
    assert d["app"]["version"] and d["database"]["engine"] == "sqlite" and d["storage"]["exists"] is True
    assert d["counts"]["companies"] == 1 and d["counts"]["templates"] == 1 and d["storage"]["template_files"] >= 1  # files on disk (the test storage folder is shared)
    assert set(d["limits"]) >= {"session_minutes", "max_upload_bytes", "allowed_origins"}
    blob = json.dumps(d).lower()
    assert "test-secret-key" not in blob and "sqlite:///" not in blob and "password" not in blob


def test_pdf_self_test_reports_success_and_failure(client, admin, monkeypatch):
    from app.document_engine.pdf import PdfConversionError
    from app.services import documents

    _fake_pdf(monkeypatch)
    ok = client.post(f"{URL}/system/test-pdf", headers=admin).json()
    assert ok["ok"] is True and ok["bytes"] > 0 and "ms" in ok

    def boom(*_a, **_k):
        raise PdfConversionError("LibreOffice (soffice) was not found.")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", boom)
    bad = client.post(f"{URL}/system/test-pdf", headers=admin).json()
    assert bad == {"ok": False, "error": "LibreOffice (soffice) was not found."}
    actions = [x["action"] for x in client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]]
    assert actions.count("SYSTEM_PDF_TEST") == 2


def test_wizard_style_flow_unchanged_by_default(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template, with_dates=False)
    assert req["status"] == "PENDING_ADMIN"  # incomplete data is still accepted unless the policy is switched on
