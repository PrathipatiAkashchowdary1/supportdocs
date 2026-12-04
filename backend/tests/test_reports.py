"""Reports page: scoped summary numbers and CSV exports."""
import csv
import io

from app.models import AuditLog
from tests.test_documents import _setup_request
from tests.test_generation import _approve, _fake_pdf

S = "/api/reports/summary"
X = "/api/reports/export"


def parse(resp):
    assert resp.status_code == 200, resp.text
    text = resp.content.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def make_data(client, admin, cons_a, company, template, monkeypatch):
    """Two requests from cons_a: one generated, one still pending."""
    _fake_pdf(monkeypatch)
    done = _setup_request(client, cons_a, admin, company, template)[2]["id"]
    pending = _setup_request(client, cons_a, admin, company, template)[2]["id"]
    _approve(client, admin, done)
    assert client.post(f"/api/letter-requests/{done}/generate", headers=admin).status_code == 201
    return done, pending


def test_requires_sign_in(client):
    assert client.get(S).status_code == 401
    assert client.get(X, params={"dataset": "requests"}).status_code == 401


def test_summary_numbers(client, admin, cons_a, company, template, monkeypatch):
    make_data(client, admin, cons_a, company, template, monkeypatch)
    d = client.get(S, headers=admin).json()
    t = d["totals"]
    assert (t["requests"], t["completed"], t["open"], t["documents"]) == (2, 1, 1, 1)
    statuses = {x["status"]: x["count"] for x in d["by_status"]}
    assert statuses.pop("PENDING_ADMIN") == 1 and sum(statuses.values()) == 1
    assert d["by_type"][0]["requests"] == 2 and d["by_type"][0]["completed"] == 1
    assert len(d["by_month"]) == 1 and d["by_month"][0]["requests"] == 2
    assert d["turnaround"]["count"] == 1 and d["turnaround"]["average_hours"] is not None
    assert d["by_consultancy"][0]["requests"] == 2 and d["by_company"] == [{"name": company["name"], "documents": 1}]


def test_summary_filters(client, admin, cons_a, company, template, monkeypatch):
    make_data(client, admin, cons_a, company, template, monkeypatch)
    assert client.get(S, headers=admin, params={"date_from": "2000-01-01", "date_to": "2000-12-31"}).json()["totals"]["requests"] == 0
    assert client.get(S, headers=admin, params={"letter_type": "Nothing Like This"}).json()["totals"]["requests"] == 0
    assert client.get(S, headers=admin, params={"status": "PENDING_ADMIN"}).json()["totals"]["requests"] == 1
    assert client.get(S, headers=admin, params={"consultancy_id": 999999}).json()["totals"]["requests"] == 0
    assert client.get(S, headers=admin, params={"date_from": "2026-02-01", "date_to": "2026-01-01"}).status_code == 422
    assert client.get(S, headers=admin, params={"status": "BOGUS"}).status_code == 422


def test_each_role_sees_only_its_own_data(client, admin, cons_a, cons_b, company, template, monkeypatch):
    make_data(client, admin, cons_a, company, template, monkeypatch)
    mine = client.get(S, headers=cons_a).json()
    assert mine["totals"]["requests"] == 2 and mine["by_consultancy"] is None and mine["by_company"] is None
    other = client.get(S, headers=cons_b).json()
    assert other["totals"]["requests"] == 0 and other["totals"]["documents"] == 0
    # a consultancy cannot widen its view with the admin-only filter
    assert client.get(S, headers=cons_b, params={"consultancy_id": 1}).json()["totals"]["requests"] == 0
    for dataset in ("requests", "documents", "employees"):
        assert parse(client.get(X, headers=cons_b, params={"dataset": dataset})) == []


def test_requests_export(client, admin, cons_a, company, template, monkeypatch):
    done, _ = make_data(client, admin, cons_a, company, template, monkeypatch)
    r = client.get(X, headers=admin, params={"dataset": "requests"})
    rows = parse(r)
    assert len(rows) == 2 and r.headers["X-Export-Rows"] == "2" and r.headers["X-Export-Truncated"] == "false"
    assert r.headers["Content-Disposition"].startswith('attachment; filename="requests-')
    by_status = {x["status"]: x for x in rows}
    assert by_status["PENDING_ADMIN"]["document_number"] == ""
    generated = next(x for x in rows if x["document_number"])
    assert generated["requested_by"] == "cons_a" and generated["company"] == company["name"]
    assert len(parse(client.get(X, headers=admin, params={"dataset": "requests", "status": "PENDING_ADMIN"}))) == 1
    assert len(parse(client.get(X, headers=cons_a, params={"dataset": "requests"}))) == 2


def test_documents_and_employees_export(client, admin, cons_a, company, template, monkeypatch):
    make_data(client, admin, cons_a, company, template, monkeypatch)
    docs = parse(client.get(X, headers=admin, params={"dataset": "documents"}))
    assert len(docs) == 1 and docs[0]["request_number"] and docs[0]["company"] == company["name"]
    emps = client.get(X, headers=cons_a, params={"dataset": "employees"})
    rows = parse(emps)
    assert rows and set(rows[0]) == {
        "employee_code", "name", "email", "phone", "designation", "department", "employment_status", "consultancy", "added_utc",
    }  # no date of birth / address / pay data


def test_export_is_formula_safe(client, admin, cons_a, db):
    client.post("/api/employees", headers=cons_a, json={"full_name": "=HYPERLINK(\"http://evil\")"})
    rows = parse(client.get(X, headers=cons_a, params={"dataset": "employees"}))
    assert rows[0]["name"].startswith("'=")


def test_unknown_dataset_and_audit_trail(client, admin, cons_a, db):
    assert client.get(X, headers=admin, params={"dataset": "passwords"}).status_code == 422
    assert client.get(X, headers=admin).status_code == 422
    client.get(X, headers=cons_a, params={"dataset": "employees"})
    entry = db.query(AuditLog).filter(AuditLog.action == "REPORT_EXPORTED").one()
    assert entry.entity_id == "employees" and entry.new_values["rows"] == 0
    listed = client.get("/api/audit-logs", headers=admin, params={"action": "REPORT_EXPORTED"}).json()["items"]
    assert listed[0]["label"] == "Exported a report" and listed[0]["category"] == "system"


def test_employee_user_sees_only_themselves(client, admin, user_a, user_b):
    client.post("/api/employees", headers=user_a, json={"full_name": "Solo A"})
    client.post("/api/employees", headers=user_b, json={"full_name": "Solo B"})
    assert [x["name"] for x in parse(client.get(X, headers=user_a, params={"dataset": "employees"}))] == ["Solo A"]
    assert len(parse(client.get(X, headers=admin, params={"dataset": "employees"}))) == 2
