"""Every workflow event: who gets notified, with what category, and who must not be."""
from pathlib import Path

from tests.test_documents import _setup_request


def _fake_pdf(monkeypatch):
    from app.services import documents

    def fake_convert(_docx: Path, pdf: Path) -> None:
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)


def inbox(client, h, **params):
    return client.get("/api/notifications", headers=h, params={"page_size": 100, **params}).json()["items"]


def titles(client, h, **params):
    return [n["title"] for n in inbox(client, h, **params)]


def clear(client, *headers):
    for h in headers:
        client.post("/api/notifications/read-all", headers=h)  # keeps history; tests then look at *unread* items only


def unread(client, h):
    return [n["title"] for n in inbox(client, h, unread_only=True)]


def req_url(rid, tail=""):
    return f"/api/letter-requests/{rid}{tail}"


# ------------------------------------------------------------------ request lifecycle
def test_submission_notifies_admin_and_confirms_to_requester(client, admin, cons_a, cons_b, company, template):
    clear(client, admin)
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    assert "New document request" in unread(client, admin)
    mine = [n for n in inbox(client, cons_a) if n["title"] == "Request submitted"]
    assert len(mine) == 1 and mine[0]["category"] == "request" and mine[0]["link"] == f"requests/{req['id']}"
    assert inbox(client, cons_b) == []  # nobody else hears about it


def test_bulk_submission_sends_one_summary_each(client, admin, cons_a, company, template):
    eid, tid, _ = _setup_request(client, cons_a, admin, company, template)
    clear(client, admin, cons_a)
    items = [{"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"} for _ in range(3)]
    assert client.post("/api/letter-requests/bulk", headers=cons_a, json={"items": items}).status_code == 201
    assert unread(client, admin) == ["New document requests"]
    assert unread(client, cons_a) == ["Requests submitted"]


def test_review_approve_reject_notify_requester_but_not_the_actor(client, admin, cons_a, company, template):
    _, _, a = _setup_request(client, cons_a, admin, company, template)
    _, _, b = _setup_request(client, cons_a, admin, company, template)
    clear(client, admin, cons_a)
    client.post(req_url(a["id"], "/start-review"), headers=admin)
    client.post(req_url(a["id"], "/approve"), headers=admin)
    client.post(req_url(b["id"], "/reject"), headers=admin, json={"admin_notes": "Wrong dates"})
    got = {n["title"]: n for n in inbox(client, cons_a, unread_only=True)}
    assert set(got) == {"Request under review", "Request approved", "Request rejected"}
    assert got["Request rejected"]["kind"] == "error" and "Wrong dates" in got["Request rejected"]["message"]
    assert got["Request approved"]["kind"] == "success"
    assert unread(client, admin) == []  # the admin is never told about their own actions


def test_cancellation_goes_to_the_other_side(client, admin, cons_a, company, template):
    _, _, a = _setup_request(client, cons_a, admin, company, template)
    _, _, b = _setup_request(client, cons_a, admin, company, template)
    clear(client, admin, cons_a)
    client.post(req_url(a["id"], "/cancel"), headers=cons_a)  # requester cancels -> admins hear
    assert unread(client, admin) == ["Request cancelled"] and unread(client, cons_a) == []
    clear(client, admin)
    client.post(req_url(b["id"], "/cancel"), headers=admin)  # admin cancels -> requester hears
    n = inbox(client, cons_a, unread_only=True)
    assert [x["title"] for x in n] == ["Request cancelled"] and n[0]["kind"] == "warning"
    assert unread(client, admin) == []


def test_admin_edit_notifies_requester_and_repeated_edits_collapse(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    clear(client, cons_a)
    for note in ("first", "second", "third"):
        assert client.patch(req_url(req["id"]), headers=admin, json={"admin_notes": note}).status_code == 200
    assert unread(client, cons_a) == ["Request updated"]  # one, not three


# ------------------------------------------------------------------ documents
def test_generation_regeneration_and_revocation_are_document_events(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    client.post(req_url(req["id"], "/approve"), headers=admin)
    clear(client, admin, cons_a)

    letter = client.post(req_url(req["id"], "/generate"), headers=admin).json()
    n = inbox(client, cons_a, unread_only=True)
    assert [x["title"] for x in n] == ["Document generated"] and n[0]["category"] == "document" and letter["letter_number"] in n[0]["message"]
    assert unread(client, admin) == []

    clear(client, cons_a)
    client.post(req_url(req["id"], "/request-regeneration"), headers=cons_a)
    assert unread(client, admin) == ["Regeneration requested"] and unread(client, cons_a) == []

    clear(client, admin)
    new = client.post(f"/api/letters/{letter['id']}/regenerate", headers=admin, json={}).json()
    assert unread(client, cons_a) == ["Document regenerated"]

    clear(client, cons_a)
    client.post(f"/api/letters/{new['id']}/revoke", headers=admin)
    n = inbox(client, cons_a, unread_only=True)
    assert [x["title"] for x in n] == ["Document withdrawn"] and n[0]["kind"] == "warning"


def test_batch_generation_notifies_each_requester_once_per_document(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    ids = [_setup_request(client, cons_a, admin, company, template)[2]["id"] for _ in range(2)]
    for i in ids:
        client.post(req_url(i, "/approve"), headers=admin)
    clear(client, cons_a)
    client.post("/api/letter-requests/generate-batch", headers=admin, json={"request_ids": ids})
    assert unread(client, cons_a) == ["Document generated", "Document generated"]


# ------------------------------------------------------------------ employees & terms
def test_employee_changes_by_owner_notify_admins_and_collapse(client, admin, cons_a, cons_b):
    clear(client, admin)
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Asha Rao"}).json()["id"]
    assert unread(client, admin) == ["Employee added"]
    n = inbox(client, admin, unread_only=True)[0]
    assert n["category"] == "employee" and n["link"] == f"employees/{eid}"

    clear(client, admin)
    client.patch(f"/api/employees/{eid}", headers=cons_a, json={"phone": "123"})
    client.patch(f"/api/employees/{eid}", headers=cons_a, json={"designation": "Dev"})
    assert unread(client, admin) == ["Employee updated"]
    assert unread(client, cons_a) == [] and inbox(client, cons_b) == []

    clear(client, admin)
    client.patch(f"/api/employees/{eid}", headers=cons_a, json={"phone": "123"})  # nothing actually changed
    assert unread(client, admin) == []


def test_admin_changes_notify_the_owner_and_id_assignment_is_highlighted(client, admin, cons_a, user_a, company):
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Asha Rao"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Dev"}).json()["id"]
    clear(client, admin, cons_a)

    client.patch(f"/api/employees/{eid}", headers=admin, json={"department": "IT"})
    assert unread(client, cons_a) == ["Employee updated"]
    clear(client, cons_a)

    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"], "employee_code": "E1"})
    n = inbox(client, cons_a, unread_only=True)
    assert [x["title"] for x in n] == ["Employee ID / company assigned"] and n[0]["kind"] == "success"
    assert "Employee ID" in n[0]["message"] and "E1" not in n[0]["message"]  # says what changed, not the value
    assert unread(client, admin) == []

    # a term edit by the owner reaches admins
    clear(client, admin)
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a, json={"department": "Ops"})
    client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={})
    assert set(unread(client, admin)) == {"Employment term updated", "Employment term added"}


def test_individual_user_gets_profile_link(client, admin, user_a):
    me = client.post("/api/employees", headers=user_a, json={"full_name": "Solo Person"}).json()["id"]
    clear(client, admin, user_a)
    client.patch(f"/api/employees/{me}", headers=admin, json={"employee_code": "U-1"})
    n = inbox(client, user_a, unread_only=True)
    assert [x["title"] for x in n] == ["Employee ID assigned"] and n[0]["link"] == "profile"


def test_admin_created_employee_notifies_the_consultancy(client, admin, cons_a):
    cid = client.get("/api/consultancies", headers=admin).json()["items"][0]["id"]
    clear(client, admin, cons_a)
    client.post("/api/employees", headers=admin, json={"full_name": "Added By Admin", "owner_consultancy_id": cid})
    assert unread(client, cons_a) == ["Employee added"] and unread(client, admin) == []


# ------------------------------------------------------------------ API
def test_category_filter_and_unread_breakdown(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    client.post(req_url(req["id"], "/approve"), headers=admin)
    client.post(req_url(req["id"], "/generate"), headers=admin)
    counts = client.get("/api/notifications/unread-count", headers=cons_a).json()
    assert counts["count"] == sum(counts["by_category"].values())
    assert counts["latest_id"] == max(n["id"] for n in inbox(client, cons_a))  # lets the UI toast only what is new
    assert {"request", "document", "employee"} <= set(counts["by_category"])
    assert set(titles(client, cons_a, category="document")) == {"Document generated"}
    assert all(n["category"] == "employee" for n in inbox(client, cons_a, category="employee"))
