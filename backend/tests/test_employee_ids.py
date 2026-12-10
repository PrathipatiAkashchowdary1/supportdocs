"""Employee IDs are assigned automatically, because consultancies and users never enter one."""
import re
from datetime import date

from tests.conftest import docx_bytes
from tests.test_onboarding import fake_pdf


def _term(client, owner, **term):
    eid = client.post("/api/employees", headers=owner, json={"full_name": "Joy", "destination_country": "Canada"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=owner,
                      json={"designation": "Frontend", "joining_date": "2026-08-01", "leaving_date": "2026-12-01", **term}).json()["id"]
    return eid, tid


def _term_of(client, h, eid, tid):
    return next(t for t in client.get(f"/api/employees/{eid}", headers=h).json()["terms"] if t["id"] == tid)


def test_company_on_a_term_brings_an_employee_id(client, admin, cons_a, company):
    eid, tid = _term(client, cons_a)
    assert _term_of(client, admin, eid, tid)["employee_code"] is None  # no company yet: nothing to base it on
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"]})
    code = r.json()["employee_code"]
    assert re.fullmatch(rf"[A-Z0-9]{{1,3}}{date.today():%y%m}\d{{4}}", code), code
    # an ID typed by the admin is kept; editing again does not replace it
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"employee_code": "VO-7"})
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"department": "Web"}).json()["employee_code"] == "VO-7"
    # the owner sees it too
    assert _term_of(client, cons_a, eid, tid)["employee_code"] == "VO-7"
    # an admin can clear it on purpose; it is not put back until the company is set again
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"employee_code": None}).json()["employee_code"] is None
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"department": "UI"}).json()["employee_code"] is None


def test_document_generates_without_a_typed_employee_id(client, admin, cons_a, company, monkeypatch):
    """The admin's screenshot case: company set, no Employee ID anywhere. Generation must not be blocked."""
    fake_pdf(monkeypatch)
    template = client.post(
        "/api/templates", headers=admin,
        data={"name": "Experience Letter", "letter_type": "Experience Letter", "company_id": company["id"]},
        files={"file": ("exp.docx", docx_bytes(extra="Employee ID {{EMP_ID}}"),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    ).json()
    eid, tid = _term(client, cons_a)
    rid = client.post("/api/letter-requests", headers=cons_a,
                      json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}).json()["id"]
    # company chosen on the request only (term has none), as with "Use a different company"
    client.patch(f"/api/letter-requests/{rid}", headers=admin, json={"assigned_company_id": company["id"]})
    client.post(f"/api/letter-requests/{rid}/approve", headers=admin)
    plan = client.get(f"/api/letter-requests/{rid}/generation-plan", headers=admin).json()
    employee = next(c for c in plan["checks"] if c["key"] == "employee")
    assert "employee_code" not in employee["missing"]
    r = client.post(f"/api/letter-requests/{rid}/generate", headers=admin,
                    json={"company_id": company["id"], "template_id": template["id"]})
    assert r.status_code == 201, r.text
    assert _term_of(client, admin, eid, tid)["employee_code"]  # assigned while generating
