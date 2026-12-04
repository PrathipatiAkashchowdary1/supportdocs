import pytest

EMP = {"full_name": "Akash Chowdary", "gender": "Male"}


@pytest.mark.parametrize("who", ["user_a", "cons_a"])
def test_employee_id_locked_for_owners(client, who, request, admin):
    h = request.getfixturevalue(who)
    # cannot fill on create
    r = client.post("/api/employees", json={**EMP, "employee_code": "E-1"}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FIELD_LOCKED"
    eid = client.post("/api/employees", json=EMP, headers=h).json()["id"]
    # cannot fill / change on update
    r = client.patch(f"/api/employees/{eid}", json={"employee_code": "E-1"}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["details"] == ["employee_code"]
    # admin can; afterwards the owner still cannot change it, but can send the unchanged value and edit other fields
    assert client.patch(f"/api/employees/{eid}", json={"employee_code": "E-100"}, headers=admin).json()["employee_code"] == "E-100"
    assert client.patch(f"/api/employees/{eid}", json={"employee_code": "E-999"}, headers=h).status_code == 403
    ok = client.patch(f"/api/employees/{eid}", json={"employee_code": "E-100", "department": "IT"}, headers=h)
    assert ok.status_code == 200 and ok.json()["department"] == "IT"
    assert client.get(f"/api/employees/{eid}", headers=h).json()["employee_code"] == "E-100"


@pytest.mark.parametrize("who", ["user_a", "cons_a"])
def test_company_id_and_term_employee_id_locked_for_owners(client, who, request, admin, company):
    h = request.getfixturevalue(who)
    eid = client.post("/api/employees", json=EMP, headers=h).json()["id"]
    for field, value in (("company_id", company["id"]), ("employee_code", "T-1")):
        r = client.post(f"/api/employees/{eid}/terms", json={field: value}, headers=h)
        assert r.status_code == 403 and r.json()["error"]["code"] == "FIELD_LOCKED", field
    tid = client.post(f"/api/employees/{eid}/terms", json={"designation": "Dev"}, headers=h).json()["id"]
    for body in ({"company_id": company["id"]}, {"employee_code": "T-1"}, {"company_id": None, "employee_code": "x"}):
        assert client.patch(f"/api/employees/{eid}/terms/{tid}", json=body, headers=h).status_code == 403
    # admin assigns both
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", json={"company_id": company["id"], "employee_code": "T-1"}, headers=admin)
    assert r.status_code == 200 and r.json()["company_name"] == "VividOne" and r.json()["employee_code"] == "T-1"
    # owner cannot unset them either, but may edit other fields
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", json={"company_id": None}, headers=h).status_code == 403
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", json={"designation": "Lead"}, headers=h).status_code == 200
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", json={"designation": "Lead", "company_id": company["id"]}, headers=h).status_code == 200


def test_admin_can_set_everything_on_any_employee(client, admin, user_a, cons_a, company):
    for h in (user_a, cons_a):
        eid = client.post("/api/employees", json=EMP, headers=h).json()["id"]
        r = client.patch(f"/api/employees/{eid}", headers=admin, json={"employee_code": "A1", "full_name": "Renamed", "department": "HR"})
        assert r.status_code == 200 and r.json()["full_name"] == "Renamed"
        t = client.post(f"/api/employees/{eid}/terms", headers=admin, json={"company_id": company["id"], "employee_code": "A1"})
        assert t.status_code == 201


def test_admin_edits_users_templates_requests(client, admin, user_a, cons_a, company, template, db):
    from app.models import User
    uid = db.query(User).filter_by(username="user_a").one().id
    cid = db.query(User).filter_by(username="cons_a").one().id
    adm = db.query(User).filter_by(username="admin").one().id
    assert client.patch(f"/api/users/{uid}", json={"username": "Renamed_User"}, headers=admin).json()["user"]["username"] == "renamed_user"
    assert client.patch(f"/api/users/{uid}", json={"username": "admin"}, headers=admin).status_code == 409
    assert client.patch(f"/api/users/{uid}", json={"role": "ADMIN"}, headers=admin).json()["user"]["role"] == "ADMIN"
    assert client.patch(f"/api/users/{cid}", json={"role": "ADMIN"}, headers=admin).status_code == 409
    assert client.patch(f"/api/users/{adm}", json={"role": "USER"}, headers=admin).status_code == 400
    # template edit
    r = client.patch(f"/api/templates/{template['id']}", headers=admin, json={"name": "Experience v-renamed", "description": "d"})
    assert r.status_code == 200 and r.json()["name"] == "Experience v-renamed"
    # request edit (open only)
    eid = client.post("/api/employees", json=EMP, headers=cons_a).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", json={}, headers=cons_a).json()["id"]
    req = client.post("/api/letter-requests", headers=cons_a,
                      json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"}).json()
    e = client.patch(f"/api/letter-requests/{req['id']}", headers=admin, json={"admin_notes": "checked", "params": {"month_year": "Oct-2026"}})
    assert e.status_code == 200 and e.json()["admin_notes"] == "checked" and e.json()["params"] == {"month_year": "Oct-2026"}
    assert client.patch(f"/api/letter-requests/{req['id']}", headers=cons_a, json={"admin_notes": "x"}).status_code == 403
    assert client.patch(f"/api/letter-requests/{req['id']}", headers=admin, json={"letter_type": "Nope"}).status_code == 422
    client.post(f"/api/letter-requests/{req['id']}/reject", json={"admin_notes": "no"}, headers=admin)
    assert client.patch(f"/api/letter-requests/{req['id']}", headers=admin, json={"admin_notes": "x"}).status_code == 409


def _emp_with_term(client, h):
    eid = client.post("/api/employees", json=EMP, headers=h).json()["id"]
    return eid, client.post(f"/api/employees/{eid}/terms", json={}, headers=h).json()["id"]


def test_bulk_submission_consultancy(client, cons_a, cons_b, template):
    e1, t1 = _emp_with_term(client, cons_a)
    e2, t2 = _emp_with_term(client, cons_a)
    foreign_e, foreign_t = _emp_with_term(client, cons_b)
    item = lambda e, t, lt="Experience Letter": {"employee_id": e, "employee_term_id": t, "letter_type": lt}  # noqa: E731
    r = client.post("/api/letter-requests/bulk", headers=cons_a, json={"items": [
        item(e1, t1), item(e2, t2), item(e1, t1), item(foreign_e, foreign_t), item(e1, t1, "Nonsense"), item(e1, t2),
    ]})
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["total"], d["created"], d["failed"]) == (6, 3, 3)
    ok = [x for x in d["results"] if x["success"]]
    assert len({x["request"]["request_number"] for x in ok}) == 3  # unique numbers
    assert {x["request"]["status"] for x in ok} == {"PENDING_ADMIN"}
    assert {x["error"]["code"] for x in d["results"] if not x["success"]} == {"NOT_FOUND", "INVALID_LETTER_TYPE", "INVALID_TERM"}
    # nothing leaked into the other consultancy
    assert client.get("/api/letter-requests", headers=cons_b).json()["total"] == 0
    assert client.get("/api/letter-requests", headers=cons_a).json()["total"] == 3
    assert len({x["request"]["batch_id"] for x in ok}) == 1 and ok[0]["request"]["batch_id"] == d["batch_id"]


def test_bulk_submission_user_and_limits(client, user_a, template):
    e, t = _emp_with_term(client, user_a)
    items = [{"employee_id": e, "employee_term_id": t, "letter_type": "Experience Letter"} for _ in range(10)]
    d = client.post("/api/letter-requests/bulk", headers=user_a, json={"items": items}).json()
    assert d["created"] == 10 and client.get("/api/dashboard", headers=user_a).json()["stats"]["pending_requests"] == 10
    # all failing -> 422 with details, nothing created
    bad = client.post("/api/letter-requests/bulk", headers=user_a, json={"items": [{**items[0], "letter_type": "X"}]})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "BULK_ALL_FAILED"
    assert client.get("/api/letter-requests", headers=user_a).json()["total"] == 10
    # size limits
    assert client.post("/api/letter-requests/bulk", headers=user_a, json={"items": []}).status_code == 422
    assert client.post("/api/letter-requests/bulk", headers=user_a, json={"items": items * 11}).status_code == 422
    assert client.post("/api/letter-requests/bulk", json={"items": items}).status_code == 401


def test_bulk_requests_can_all_be_generated_by_admin(client, admin, cons_a, company, template):
    e, t = _emp_with_term(client, cons_a)
    client.patch(f"/api/employees/{e}/terms/{t}", headers=admin, json={
        "company_id": company["id"], "employee_code": "E1", "designation": "Dev", "joining_date": "2025-01-01", "leaving_date": "2025-12-31"})
    d = client.post("/api/letter-requests/bulk", headers=cons_a, json={"items": [
        {"employee_id": e, "employee_term_id": t, "letter_type": "Experience Letter"} for _ in range(2)]}).json()
    for res in d["results"]:
        client.post(f"/api/letter-requests/{res['request']['id']}/approve", headers=admin)
        g = client.post(f"/api/letter-requests/{res['request']['id']}/generate", headers=admin,
                        json={"company_id": company["id"], "template_id": template["id"], "letter_date": "2026-10-05"})
        assert g.status_code == 201, g.text
    assert client.get("/api/letters", headers=cons_a).json()["total"] == 2
