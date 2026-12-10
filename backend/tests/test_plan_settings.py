"""Administrators edit each plan's category, price and what it includes; registration and payments follow the edits."""
import pytest

from tests.test_registration_payments import _pay, _register, _request, _template

pytestmark = pytest.mark.plans  # real plan checks (see conftest)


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
    assert _edit(client, admin, PLAN_2={"name": "Plan 1"}).status_code == 422  # two plans with one name


def _body(client, admin):
    data = client.get("/api/admin/plans", headers=admin).json()
    plans_ = [{k: p[k] for k in ("code", "name", "category", "amount", "features")} for p in data["values"]["plans"]]
    added = [{k: f[k] for k in ("key", "label", "letter_types")} for f in data["values"]["features"] if not f["builtin"]]
    return {"plans": plans_, "features": added}


def test_admin_adds_a_plan_and_an_included_item(client, admin, cons_a, company):
    body = _body(client, admin)
    body["features"].append({"label": "Visa support letter", "letter_types": ["Visa Support Letter"]})
    r = client.put("/api/admin/plans", headers=admin, json=body)
    assert r.status_code == 200, r.text
    item = next(f for f in r.json()["values"]["features"] if f["label"] == "Visa support letter")
    assert item["builtin"] is False and item["key"].startswith("x_")

    body = _body(client, admin)
    body["plans"].append({"category": "Visa", "amount": "4500", "features": ["experience", item["key"]]})
    r = client.put("/api/admin/plans", headers=admin, json=body)
    assert r.status_code == 200, r.text
    new = r.json()["values"]["plans"][-1]
    assert (new["code"], new["name"], new["amount"]) == ("PLAN_8", "Plan 8", "4500.00")
    assert "Visa Support Letter" in new["letter_types"]
    # the new document type is now limited by plans: a term on a plan without the item cannot request it
    assert "Visa Support Letter" in client.get("/api/plans", headers=cons_a).json()["gated_letter_types"]

    # a consultancy can register a term on the new plan and pays its price
    eid, tid = _register(client, cons_a, "PLAN_8")
    pay = _pay(client, cons_a, eid, tid, "808080808080").json()["payment"]
    assert pay["amount"] == "4500.00"
    client.post(f"/api/payments/{pay['id']}/approve", headers=admin, json={})
    _template(client, admin, company, "Visa Support Letter")
    assert _request(client, cons_a, eid, tid, "Visa Support Letter").status_code == 201
    eid2, tid2 = _register(client, cons_a, "PLAN_2")
    pay2 = _pay(client, cons_a, eid2, tid2, "818181818181").json()["payment"]
    client.post(f"/api/payments/{pay2['id']}/approve", headers=admin, json={})
    assert _request(client, cons_a, eid2, tid2, "Visa Support Letter").status_code == 403


def test_plans_in_use_cannot_be_removed(client, admin, cons_a):
    body = _body(client, admin)
    body["plans"] = [p for p in body["plans"] if p["code"] != "PLAN_7"]  # nobody uses Plan 7 yet
    r = client.put("/api/admin/plans", headers=admin, json=body)
    assert r.status_code == 200 and "PLAN_7" not in [p["code"] for p in r.json()["values"]["plans"]]

    _register(client, cons_a, "PLAN_3")
    assert "PLAN_3" in client.get("/api/admin/plans", headers=admin).json()["in_use"]
    body = _body(client, admin)
    body["plans"] = [p for p in body["plans"] if p["code"] != "PLAN_3"]
    r = client.put("/api/admin/plans", headers=admin, json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PLAN_IN_USE"


def test_old_saved_plans_keep_the_certificate_after_the_split(client, admin, cons_a):
    """Plans saved when one item covered the experience letter and the certificate keep both documents."""
    from app.database.session import session_factory
    from app.models import SiteContent
    from app.services import plans as plans_service

    old = {"plans": [{"code": "PLAN_1", "category": "Course", "amount": "1000", "features": ["experience"]},
                     {"code": "PLAN_2", "category": "Internship", "amount": "2000", "features": ["offer"]}]}
    with session_factory()() as db:
        db.add(SiteContent(key=plans_service.STORE_KEY, value=old))
        db.commit()
    plans_service.invalidate()
    p = {x["code"]: x for x in client.get("/api/plans", headers=cons_a).json()["plans"]}
    assert set(p["PLAN_1"]["features"]) == {"experience", "certificate"}
    assert p["PLAN_1"]["letter_types"] == ["Experience Letter", "Internship Certificate"]
    assert "certificate" not in p["PLAN_2"]["features"]
    # once saved again, the items are separate: the certificate can be taken off on its own
    r = _edit(client, admin, PLAN_1={"features": ["experience"]})
    assert r.status_code == 200 and _plans(client, cons_a)["PLAN_1"]["letter_types"] == ["Experience Letter"]
