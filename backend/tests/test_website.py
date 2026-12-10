"""Public registration form, the admin inbox, and the editable website content."""
import copy

import pytest

from app.routers import public
from app.services import site_content

FORM = {"name": "Asha Rao", "email": "Asha@Example.com", "phone": "+91 98765 43210", "message": "We would like to register our consultancy."}


@pytest.fixture(autouse=True)
def _reset_limiter():
    public.inquiry_limiter.reset()
    yield
    public.inquiry_limiter.reset()


def send(client, **over):
    return client.post("/api/public/inquiries", json={**FORM, **over})


# ------------------------------------------------------------------ public form
def test_visitor_can_send_a_message_without_signing_in(client, admin):
    r = send(client)
    assert r.status_code == 201 and r.json() == {"ok": True}
    items = client.get("/api/inquiries", headers=admin).json()["items"]
    assert len(items) == 1
    got = items[0]
    assert got["name"] == "Asha Rao" and got["email"] == "asha@example.com" and got["phone"] == "+91 98765 43210"
    assert got["status"] == "new" and got["message"] == FORM["message"]


def test_message_notifies_every_active_admin(client, admin):
    send(client)
    notes = client.get("/api/notifications", headers=admin).json()["items"]
    assert any(n["title"] == "New registration message" and n["link"] == "inquiries" for n in notes)


@pytest.mark.parametrize("bad", [
    {"name": "A"}, {"name": ""}, {"email": "not-an-email"}, {"phone": "abc"}, {"phone": "123"}, {"message": "hi"}, {"message": "x" * 2001},
    {"unknown": "field"},
])
def test_invalid_form_is_refused(client, admin, bad):
    assert send(client, **bad).status_code == 422
    assert client.get("/api/inquiries", headers=admin).json()["total"] == 0


def test_honeypot_stores_nothing(client, admin):
    assert send(client, website="http://spam.example").status_code == 201
    assert client.get("/api/inquiries", headers=admin).json()["total"] == 0


def test_form_is_rate_limited(client, admin):
    codes = [send(client).status_code for _ in range(public.INQUIRY_LIMIT + 2)]
    assert codes[: public.INQUIRY_LIMIT] == [201] * public.INQUIRY_LIMIT
    assert codes[-1] == 429
    assert client.get("/api/inquiries", headers=admin).json()["total"] == public.INQUIRY_LIMIT


# ------------------------------------------------------------------ admin inbox
def test_inbox_is_admin_only(client, user_a, cons_a):
    send(client)
    assert client.get("/api/inquiries").status_code == 401
    for h in (user_a, cons_a):
        assert client.get("/api/inquiries", headers=h).status_code == 403
        assert client.get("/api/inquiries/count", headers=h).status_code == 403
        assert client.patch("/api/inquiries/1", headers=h, json={"status": "resolved"}).status_code == 403
        assert client.delete("/api/inquiries/1", headers=h).status_code == 403


def test_filter_search_count_update_delete(client, admin):
    send(client)
    send(client, name="Ben Cook", email="ben@example.org", phone="9876543210", message="Question about pricing for ten users.")
    assert client.get("/api/inquiries/count", headers=admin).json() == {"new": 2, "total": 2}
    assert client.get("/api/inquiries?q=pricing", headers=admin).json()["total"] == 1
    assert client.get("/api/inquiries?q=asha@", headers=admin).json()["total"] == 1

    first = client.get("/api/inquiries?q=asha", headers=admin).json()["items"][0]
    r = client.patch(f"/api/inquiries/{first['id']}", headers=admin, json={"status": "in_progress", "admin_note": "  Called back  "})
    assert r.status_code == 200 and r.json()["status"] == "in_progress" and r.json()["admin_note"] == "Called back"
    assert client.get("/api/inquiries/count", headers=admin).json() == {"new": 1, "total": 2}
    assert client.get("/api/inquiries?status=in_progress", headers=admin).json()["total"] == 1
    assert client.get("/api/inquiries?status=bogus", headers=admin).status_code == 422
    assert client.patch(f"/api/inquiries/{first['id']}", headers=admin, json={"status": "bogus"}).status_code == 422

    assert client.delete(f"/api/inquiries/{first['id']}", headers=admin).status_code == 204
    assert client.delete(f"/api/inquiries/{first['id']}", headers=admin).status_code == 404
    assert client.get("/api/inquiries/count", headers=admin).json()["total"] == 1

    actions = [x["action"] for x in client.get("/api/audit-logs?page_size=100", headers=admin).json()["items"]]
    assert "INQUIRY_UPDATED" in actions and "INQUIRY_DELETED" in actions


# ------------------------------------------------------------------ site content
def test_public_site_returns_defaults_without_signing_in(client):
    r = client.get("/api/public/site")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"pricing", "consultancy", "contact"} and len(body["pricing"]["plans"]) >= 1


def test_admin_edits_prices_and_information(client, admin):
    cur = client.get("/api/site-content", headers=admin).json()
    assert cur["values"] == cur["defaults"]
    doc = copy.deepcopy(cur["values"])
    doc["pricing"]["plans"][0].update(price="₹1,999", period="per month", features=["  One  ", "", "Two"])
    doc["consultancy"]["body"] = "New consultancy text"
    doc["contact"].update(phone="+91 11111 22222", email="hello@example.com")
    r = client.put("/api/site-content", headers=admin, json=doc)
    assert r.status_code == 200, r.text
    assert r.json()["values"]["pricing"]["plans"][0]["features"] == ["One", "Two"]

    live = client.get("/api/public/site").json()  # visitors see the change at once, without signing in
    assert live["pricing"]["plans"][0]["price"] == "₹1,999" and live["consultancy"]["body"] == "New consultancy text"
    assert live["contact"]["phone"] == "+91 11111 22222"
    assert "SITE_CONTENT_UPDATED" in [x["action"] for x in client.get("/api/audit-logs?page_size=100", headers=admin).json()["items"]]


def test_site_content_is_validated_and_admin_only(client, admin, user_a):
    doc = site_content.defaults()
    assert client.put("/api/site-content", json=doc).status_code == 401
    assert client.put("/api/site-content", headers=user_a, json=doc).status_code == 403
    assert client.get("/api/site-content", headers=user_a).status_code == 403

    bad = copy.deepcopy(doc)
    bad["pricing"]["plans"][0]["name"] = ""
    assert client.put("/api/site-content", headers=admin, json=bad).status_code == 422
    bad = copy.deepcopy(doc)
    bad["pricing"]["plans"] = bad["pricing"]["plans"] * 3  # more than six plans
    assert client.put("/api/site-content", headers=admin, json=bad).status_code == 422
    bad = copy.deepcopy(doc)
    bad["surprise"] = 1
    assert client.put("/api/site-content", headers=admin, json=bad).status_code == 422
    assert client.get("/api/public/site").json() == doc  # nothing was saved


def test_corrupt_stored_content_falls_back_to_defaults(client, db):
    from app.models import SiteContent

    db.add(SiteContent(key=site_content.KEY, value={"pricing": "garbage"}))
    db.commit()
    assert client.get("/api/public/site").json() == site_content.defaults()
