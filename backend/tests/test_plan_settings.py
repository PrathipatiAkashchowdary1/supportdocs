"""Administrators edit each plan's category, price and what it includes; registration and payments follow the edits."""
from tests.test_registration_payments import _pay, _register, _request, _template


def _plans(client, h):
    return {p["code"]: p for p in client.get("/api/plans", headers=h).json()["plans"]}


def _edit(client, admin, **changes):
    cur = client.get("/api/admin/plans", headers=admin).json()["values"]["plans"]
    body = {"plans": [{"code": p["code"], "category": p["category"], "amount": p["amount"], "features": p["features"]}
                      | changes.get(p["code"], {}) for p in cur]}
    return client.put("/api/admin/plans", headers=admin, json=body)


def test_only_admins_see_and_change_plans(client, admin, cons_a, user_a):
    r = client.get("/api/admin/plans", headers=admin)
    assert r.status_code == 200 and len(r.json()["values"]["plans"]) == 7
    assert r.json()["defaults"]["plans"][1]["amount"] == "2000"
    for h in (cons_a, user_a):
        assert client.get("/api/admin/plans", headers=h).status_code == 403
        assert client.put("/api/admin/plans", headers=h, json={"plans": []}).status_code == 403


def test_edited_price_category_and_documents_apply(client, admin, cons_a, company):
    r = _edit(client, admin, PLAN_2={"category": "Internship Pro", "amount": "2500.50", "features": ["experience", "offer", "relieving"]})
    assert r.status_code == 200, r.text
    p2 = _plans(client, cons_a)["PLAN_2"]
    assert (p2["category"], p2["amount"]) == ("Internship Pro", "2500.50")
    assert "Relieving Letter" in p2["letter_types"]

    # a new payment is charged the new price
    eid, tid = _register(client, cons_a, "PLAN_2")
    pay = _pay(client, cons_a, eid, tid, "123412341234").json()["payment"]
    assert pay["amount"] == "2500.50"
    client.post(f"/api/payments/{pay['id']}/approve", headers=admin, json={})
    # and the term may now request what the edited plan includes
    _template(client, admin, company, "Relieving Letter")
    assert _request(client, cons_a, eid, tid, "Relieving Letter").status_code == 201

    # the change is recorded; restoring the defaults puts the price back
    assert any(a["action"] == "PLANS_UPDATED" for a in client.get("/api/audit-logs", headers=admin).json()["items"])
    defaults = client.get("/api/admin/plans", headers=admin).json()["defaults"]["plans"]
    body = {"plans": [{k: p[k] for k in ("code", "category", "amount", "features")} for p in defaults]}
    assert client.put("/api/admin/plans", headers=admin, json=body).status_code == 200
    assert _plans(client, cons_a)["PLAN_2"]["amount"] == "2000.00"


def test_bad_plan_edits_are_refused(client, admin):
    assert _edit(client, admin, PLAN_1={"amount": "-5"}).status_code == 422
    assert _edit(client, admin, PLAN_1={"category": ""}).status_code == 422
    assert _edit(client, admin, PLAN_1={"features": ["no_such_thing"]}).status_code == 422
    cur = client.get("/api/admin/plans", headers=admin).json()["values"]["plans"]
    body = {"plans": [{k: p[k] for k in ("code", "category", "amount", "features")} for p in cur[:6]]}
    assert client.put("/api/admin/plans", headers=admin, json=body).status_code == 422  # every plan exactly once
