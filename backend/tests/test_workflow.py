"""Approval workflow, status history and in-app notifications."""
from pathlib import Path

from tests.test_documents import _setup_request


def _fake_pdf(monkeypatch):
    from app.services import documents

    def fake_convert(_docx: Path, pdf: Path) -> None:
        pdf.write_bytes(b"%PDF-test\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)


def _assign(company, template):
    return {"company_id": company["id"], "template_id": template["id"], "letter_date": "2026-10-05"}


def test_generation_requires_approval_and_review_flow(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    rid = req["id"]
    url = f"/api/letter-requests/{rid}"

    # every non-approved state is blocked by the server
    r = client.post(f"{url}/generate", json=_assign(company, template), headers=admin)
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_APPROVED"
    assert client.post(f"{url}/start-review", headers=admin).json()["status"] == "UNDER_REVIEW"
    assert client.post(f"{url}/generate", json=_assign(company, template), headers=admin).status_code == 409
    # non-admins cannot review / approve
    assert client.post(f"{url}/approve", headers=cons_a).status_code == 403
    assert client.post(f"{url}/start-review", headers=cons_a).status_code == 403

    assert client.post(f"{url}/approve", json={"note": "Looks right"}, headers=admin).json()["status"] == "APPROVED"
    # cannot approve twice, and a consultancy can no longer cancel an approved request
    assert client.post(f"{url}/approve", headers=admin).status_code == 409
    assert client.post(f"{url}/cancel", headers=cons_a).status_code == 409
    assert client.post(f"{url}/generate", json=_assign(company, template), headers=admin).status_code == 201

    states = [h["to_status"] for h in client.get(f"{url}/history", headers=cons_a).json()]
    assert states == ["PENDING_ADMIN", "UNDER_REVIEW", "APPROVED", "GENERATED"]


def test_reject_requires_reason_and_is_final(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    url = f"/api/letter-requests/{req['id']}"
    assert client.post(f"{url}/reject", json={"admin_notes": ""}, headers=admin).status_code == 422
    assert client.post(f"{url}/reject", json={"admin_notes": "Wrong dates"}, headers=admin).status_code == 200
    assert client.post(f"{url}/approve", headers=admin).status_code == 409
    assert client.post(f"{url}/generate", json=_assign(company, template), headers=admin).status_code == 409
    hist = client.get(f"{url}/history", headers=cons_a).json()
    assert hist[-1]["to_status"] == "REJECTED" and hist[-1]["note"] == "Wrong dates"
    assert hist[-1]["actor_username"] == "admin"


def test_history_is_scoped_to_owner(client, admin, cons_a, cons_b, user_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    url = f"/api/letter-requests/{req['id']}/history"
    assert client.get(url, headers=cons_b).status_code == 404
    assert client.get(url, headers=user_a).status_code == 404
    assert client.get(url, headers=admin).status_code == 200


def test_notifications_flow_and_privacy(client, admin, cons_a, cons_b, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    # the submission notified the admin, and confirmed to the requester
    assert client.get("/api/notifications/unread-count", headers=admin).json()["count"] >= 1
    mine = client.get("/api/notifications", headers=cons_a).json()["items"]
    assert "Request submitted" in [n["title"] for n in mine]
    before = client.get("/api/notifications/unread-count", headers=cons_a).json()["count"]

    client.post(f"/api/letter-requests/{req['id']}/approve", headers=admin)
    items = client.get("/api/notifications", headers=cons_a).json()["items"]
    approved = next(n for n in items if n["title"] == "Request approved")
    assert approved["link"] == f"requests/{req['id']}" and approved["is_read"] is False and approved["category"] == "request"
    assert client.get("/api/notifications/unread-count", headers=cons_a).json()["count"] == before + 1

    # another account can neither read nor mark them
    assert client.get("/api/notifications", headers=cons_b).json()["total"] == 0
    assert client.post(f"/api/notifications/{approved['id']}/read", headers=cons_b).status_code == 404
    assert client.post(f"/api/notifications/{approved['id']}/read", headers=cons_a).json()["is_read"] is True
    assert client.get("/api/notifications/unread-count", headers=cons_a).json()["count"] == before

    client.post("/api/notifications/read-all", headers=admin)
    assert client.get("/api/notifications/unread-count", headers=admin).json()["count"] == 0


def test_rejection_notifies_requester_with_reason(client, admin, cons_a, company, template):
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    client.post(f"/api/letter-requests/{req['id']}/reject", json={"admin_notes": "Missing PAN"}, headers=admin)
    n = client.get("/api/notifications", headers=cons_a).json()["items"][0]
    assert n["kind"] == "error" and "Missing PAN" in n["message"]
