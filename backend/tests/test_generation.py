"""PDF generation workflow for approved requests: readiness plan, automatic template selection, batch generation."""
from pathlib import Path

from tests.conftest import docx_bytes
from tests.test_documents import _setup_request

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _fake_pdf(monkeypatch):
    from app.services import documents

    def fake_convert(_docx: Path, pdf: Path) -> None:
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)


def _approve(client, admin, rid):
    assert client.post(f"/api/letter-requests/{rid}/approve", headers=admin).status_code == 200


def _check(plan, key):
    return next(c for c in plan["checks"] if c["key"] == key)


def test_plan_reports_readiness_and_picks_template(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    plan = client.get(f"/api/letter-requests/{req['id']}/generation-plan", headers=admin).json()
    assert plan["approved"] is False and plan["status"] == "PENDING_ADMIN"
    assert plan["company"]["name"] == company["name"]
    assert plan["template"]["id"] == template["id"] and plan["template"]["version"] == 1
    assert plan["ready"] is True and all(c["ok"] for c in plan["checks"])
    _approve(client, admin, req["id"])
    assert client.get(f"/api/letter-requests/{req['id']}/generation-plan", headers=admin).json()["approved"] is True


def test_plan_lists_missing_term_data(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template, with_dates=False)
    plan = client.get(f"/api/letter-requests/{req['id']}/generation-plan", headers=admin).json()
    assert plan["ready"] is False
    term = _check(plan, "term")
    assert term["ok"] is False and term["missing"] == ["joining_date", "leaving_date"]
    assert _check(plan, "employee")["ok"] is True and _check(plan, "template")["ok"] is True


def test_plan_is_admin_only(client, admin, cons_a, user_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    for h in (cons_a, user_a):
        assert client.get(f"/api/letter-requests/{req['id']}/generation-plan", headers=h).status_code == 403


def test_newest_active_template_is_used_automatically(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    v2 = client.post("/api/templates", headers=admin, files={"file": ("v2.docx", docx_bytes(), DOCX)},
                     data={"name": template["name"], "letter_type": "Experience Letter", "company_id": company["id"]}).json()
    assert v2["version"] == 2
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    _approve(client, admin, req["id"])
    plan = client.get(f"/api/letter-requests/{req['id']}/generation-plan", headers=admin).json()
    assert plan["template"]["version"] == 2 and len(plan["alternatives"]) == 2

    # one click: no body at all
    r = client.post(f"/api/letter-requests/{req['id']}/generate", headers=admin)
    assert r.status_code == 201, r.text
    assert r.json()["template_version"] == 2 and r.json()["company_name"] == company["name"]
    got = client.get(f"/api/letter-requests/{req['id']}", headers=admin).json()
    assert got["status"] == "GENERATED" and got["assigned_template_id"] == v2["id"]
    # the requester can now see and download it
    assert client.get("/api/letters", headers=cons_a).json()["total"] == 1


def test_generate_explains_missing_company_or_template(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "No Company"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a,
                      json={"designation": "Dev", "joining_date": "2025-01-01", "leaving_date": "2025-06-01"}).json()["id"]
    rid = client.post("/api/letter-requests", headers=cons_a,
                      json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}).json()["id"]
    _approve(client, admin, rid)
    r = client.post(f"/api/letter-requests/{rid}/generate", headers=admin)
    assert r.status_code == 422 and r.json()["error"]["code"] == "COMPANY_REQUIRED"
    plan = client.get(f"/api/letter-requests/{rid}/generation-plan", headers=admin).json()
    assert plan["ready"] is False and _check(plan, "template")["ok"] is False

    # a company that has no template for this type
    other = client.post("/api/companies", json={"name": "Other Co", "code": "OTH"}, headers=admin).json()
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": other["id"], "employee_code": "E9"})
    r = client.post(f"/api/letter-requests/{rid}/generate", headers=admin)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TEMPLATE_NOT_FOUND"
    assert client.get(f"/api/letter-requests/{rid}", headers=admin).json()["status"] == "APPROVED"  # nothing half-done


def test_batch_generation_reports_each_request(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    ids = [_setup_request(client, cons_a, admin, company, template)[2]["id"] for _ in range(3)]
    _approve(client, admin, ids[0])
    _approve(client, admin, ids[1])  # ids[2] stays pending
    r = client.post("/api/letter-requests/generate-batch", headers=admin, json={"request_ids": [*ids, ids[0], 99999]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["total"], d["generated"], d["failed"]) == (4, 2, 2)  # duplicate id ignored
    by_id = {x["request_id"]: x for x in d["results"]}
    assert by_id[ids[0]]["success"] and by_id[ids[1]]["success"]
    assert by_id[ids[2]]["error"]["code"] == "NOT_APPROVED"
    assert by_id[99999]["error"]["code"] == "NOT_FOUND"
    # missing data is spelled out per request
    _, _, bad = _setup_request(client, cons_a, admin, company, template, with_dates=False)
    _approve(client, admin, bad["id"])
    r2 = client.post("/api/letter-requests/generate-batch", headers=admin, json={"request_ids": [bad["id"]]}).json()["results"][0]
    assert r2["error"]["code"] == "MISSING_REQUIRED_FIELDS" and r2["missing_fields"] == ["joining_date", "leaving_date"]
    # sequential, gap-free numbers despite the failures in between
    nums = sorted(int(x["letter_number"].rsplit("-", 1)[1]) for x in d["results"] if x["success"])
    assert nums == [1, 2]
    assert client.get(f"/api/letter-requests/{ids[2]}", headers=admin).json()["status"] == "PENDING_ADMIN"
    assert client.get("/api/letters", headers=cons_a).json()["total"] == 2


def test_batch_skips_requests_that_need_input(client, admin, cons_a, company, monkeypatch):
    _fake_pdf(monkeypatch)
    t = client.post("/api/templates", headers=admin, files={"file": ("h.docx", docx_bytes(), DOCX)},
                    data={"name": "Hike", "letter_type": "Hike Letter", "company_id": company["id"]}).json()
    assert t["id"]
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Hike Person"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a,
                      json={"designation": "Dev", "joining_date": "2025-01-01", "leaving_date": "2025-06-01"}).json()["id"]
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"], "employee_code": "H1"})
    rid = client.post("/api/letter-requests", headers=cons_a,
                      json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Hike Letter"}).json()["id"]
    _approve(client, admin, rid)
    d = client.post("/api/letter-requests/generate-batch", headers=admin, json={"request_ids": [rid]}).json()
    assert d["generated"] == 0 and d["results"][0]["error"]["code"] == "NEEDS_INPUT"
    plan = client.get(f"/api/letter-requests/{rid}/generation-plan", headers=admin).json()
    assert _check(plan, "request")["missing"] == ["revised_salary"] and plan["is_hike"] is True


def test_batch_is_admin_only_and_bounded(client, admin, cons_a, user_a):
    for h in (cons_a, user_a):
        assert client.post("/api/letter-requests/generate-batch", headers=h, json={"request_ids": [1]}).status_code == 403
    assert client.post("/api/letter-requests/generate-batch", headers=admin, json={"request_ids": []}).status_code == 422
    assert client.post("/api/letter-requests/generate-batch", headers=admin, json={"request_ids": list(range(1, 27))}).status_code == 422


def test_list_filters_by_several_statuses(client, admin, cons_a, company, template):
    a = _setup_request(client, cons_a, admin, company, template)[2]["id"]
    b = _setup_request(client, cons_a, admin, company, template)[2]["id"]
    _approve(client, admin, b)
    ids = lambda q: sorted(x["id"] for x in client.get("/api/letter-requests", params=q, headers=admin).json()["items"])  # noqa: E731
    assert ids({"statuses": "APPROVED,REGENERATION_REQUESTED"}) == [b]
    assert ids({"statuses": "PENDING_ADMIN, ASSIGNED"}) == [a]
    assert ids({"statuses": "APPROVED,PENDING_ADMIN"}) == sorted([a, b])
    assert client.get("/api/letter-requests", params={"statuses": "NOPE"}, headers=admin).status_code == 422
