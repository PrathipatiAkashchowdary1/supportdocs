"""Backing endpoints for the request wizard: document types and the pre-submission check."""
from tests.test_documents import _setup_request


def test_document_types_lists_active_templates_without_leaking_files(client, admin, cons_a, company, template):
    r = client.get("/api/document-types", headers=cons_a)
    assert r.status_code == 200
    (t,) = r.json()
    assert t["letter_type"] == "Experience Letter" and t["template_count"] == 1
    assert t["company_ids"] == [company["id"]]
    assert set(t) == {"letter_type", "description", "template_count", "company_ids"}
    # inactive templates are not requestable
    client.patch(f"/api/templates/{template['id']}", json={"is_active": False}, headers=admin)
    assert client.get("/api/document-types", headers=cons_a).json() == []
    assert client.get("/api/document-types").status_code == 401


def test_check_reports_missing_fields_by_category(client, admin, cons_a, company, template):
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Asha Rao"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Developer"}).json()["id"]
    item = {"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}

    # no company on the term yet: nothing can be checked, and that is reported
    r = client.post("/api/letter-requests/check", headers=cons_a, json={"items": [item]}).json()["results"][0]
    assert r["company_assigned"] is False and r["template_found"] is False and r["ok"] is True

    # admin assigns the company: now the template's fields are checked
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"]})
    r = client.post("/api/letter-requests/check", headers=cons_a, json={"items": [item]}).json()["results"][0]
    assert r["template_found"] is True and r["ok"] is False
    missing = {m["field"]: m["category"] for m in r["missing_fields"]}
    assert missing == {"joining_date": "term", "leaving_date": "term"}

    # the owner adds the term dates
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a, json={"joining_date": "2025-01-01", "leaving_date": "2025-12-31"})
    r = client.post("/api/letter-requests/check", headers=cons_a, json={"items": [item]}).json()["results"][0]
    assert r["ok"] is True and r["missing_fields"] == []


def test_check_is_read_only_and_ownership_scoped(client, admin, cons_a, cons_b, company, template):
    eid, tid, _ = _setup_request(client, cons_a, admin, company, template)
    before = client.get("/api/letter-requests", headers=cons_a).json()["total"]
    item = {"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}
    assert client.post("/api/letter-requests/check", headers=cons_a, json={"items": [item]}).json()["results"][0]["ok"] is True
    assert client.get("/api/letter-requests", headers=cons_a).json()["total"] == before

    # another consultancy gets a per-item NOT_FOUND, not the data
    r = client.post("/api/letter-requests/check", headers=cons_b, json={"items": [item]}).json()["results"][0]
    assert r["ok"] is False and r["error"]["code"] == "NOT_FOUND"
    # a term from another employee is refused
    other = client.post("/api/employees", headers=cons_a, json={"full_name": "Other"}).json()["id"]
    r = client.post("/api/letter-requests/check", headers=cons_a, json={"items": [{**item, "employee_id": other}]}).json()["results"][0]
    assert r["error"]["code"] == "INVALID_TERM"
    assert client.post("/api/letter-requests/check", headers=cons_a, json={"items": []}).status_code == 422


def test_field_categories():
    from app.document_engine.context import field_category

    assert field_category("employee_code") == "admin" and field_category("company_name") == "admin"
    assert field_category("employee_name") == "employee" and field_category("joining_date") == "term"
    assert field_category("project_code") == "other"
