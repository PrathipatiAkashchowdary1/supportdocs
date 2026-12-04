EMP = {"full_name": "Akash Chowdary", "gender": "Male", "designation": "Developer"}


def test_user_one_employee_only(client, user_a):
    assert client.post("/api/employees", json=EMP, headers=user_a).status_code == 201
    r = client.post("/api/employees", json={**EMP, "full_name": "Second"}, headers=user_a)
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMPLOYEE_ALREADY_EXISTS"
    assert client.get("/api/employees", headers=user_a).json()["total"] == 1


def test_user_cannot_spoof_owner(client, user_a, user_b, db):
    from app.models import User
    other = db.query(User).filter_by(username="user_b").one()
    r = client.post("/api/employees", json={**EMP, "owner_user_id": other.id}, headers=user_a)
    assert r.status_code == 201 and r.json()["user_id"] != other.id  # owner field ignored for non-admins


def test_idor_user(client, user_a, user_b):
    eid = client.post("/api/employees", json=EMP, headers=user_a).json()["id"]
    assert client.get(f"/api/employees/{eid}", headers=user_b).status_code == 404
    assert client.patch(f"/api/employees/{eid}", json={"full_name": "Hacked"}, headers=user_b).status_code == 404
    assert client.get(f"/api/employees/{eid}/terms", headers=user_b).status_code == 404
    assert client.post(f"/api/employees/{eid}/terms", json={}, headers=user_b).status_code == 404
    assert client.get("/api/employees", headers=user_b).json()["total"] == 0


def test_user_update_and_terms(client, user_a):
    eid = client.post("/api/employees", json=EMP, headers=user_a).json()["id"]
    assert client.patch(f"/api/employees/{eid}", json={"department": "IT"}, headers=user_a).json()["department"] == "IT"
    t1 = client.post(f"/api/employees/{eid}/terms", json={"designation": "Dev"}, headers=user_a).json()
    t2 = client.post(f"/api/employees/{eid}/terms", json={"designation": "Senior"}, headers=user_a).json()
    t3 = client.post(f"/api/employees/{eid}/terms", json={"designation": "Lead"}, headers=user_a).json()
    assert [t1["term_number"], t2["term_number"], t3["term_number"]] == [1, 2, 3]  # not limited to two
    dup = client.post(f"/api/employees/{eid}/terms", json={"term_number": 2}, headers=user_a)
    assert dup.status_code == 409
    bad = client.post(f"/api/employees/{eid}/terms", json={"joining_date": "2026-01-01", "leaving_date": "2025-01-01"}, headers=user_a)
    assert bad.status_code == 422


def test_consultancy_many_and_isolation(client, cons_a, cons_b):
    ids = [client.post("/api/employees", json={**EMP, "full_name": f"E{i}"}, headers=cons_a).json()["id"] for i in range(3)]
    assert client.get("/api/employees", headers=cons_a).json()["total"] == 3
    assert client.get("/api/employees", headers=cons_b).json()["total"] == 0
    assert client.get(f"/api/employees/{ids[0]}", headers=cons_b).status_code == 404
    assert client.patch(f"/api/employees/{ids[0]}", json={"department": "x"}, headers=cons_b).status_code == 404
    assert client.patch(f"/api/employees/{ids[0]}", json={"department": "x"}, headers=cons_a).status_code == 200


def test_privileged_endpoints_forbidden(client, user_a, cons_a):
    for h in (user_a, cons_a):
        assert client.post("/api/companies", json={"name": "X", "code": "XX"}, headers=h).status_code == 403
        assert client.get("/api/users", headers=h).status_code == 403
        assert client.post("/api/users", json={"username": "evil", "role": "ADMIN"}, headers=h).status_code == 403
        assert client.post("/api/consultancies", json={"name": "n", "code": "CC", "username": "cc1"}, headers=h).status_code == 403
        assert client.get("/api/templates", headers=h).status_code == 403
        assert client.get("/api/audit-logs", headers=h).status_code == 403
        assert client.get("/api/admin/dashboard", headers=h).status_code == 403
        assert client.post("/api/letter-requests/1/generate", headers=h).status_code == 403
        assert client.put("/api/letter-requests/1/assign", json={"company_id": 1, "template_id": 1}, headers=h).status_code == 403


def test_admin_creates_credentials(client, admin):
    r = client.post("/api/users", json={"username": "New.User", "role": "USER"}, headers=admin)
    assert r.status_code == 201
    creds = r.json()["credentials"]
    assert creds["username"] == "new.user" and creds["temporary_password"]
    login_r = client.post("/api/auth/login", json={"username": "new.user", "password": creds["temporary_password"]})
    assert login_r.status_code == 200 and login_r.json()["user"]["must_change_password"] is True
    assert client.post("/api/users", json={"username": "new.user", "role": "USER"}, headers=admin).status_code == 409
    c = client.post("/api/consultancies", json={"name": "Acme HR", "code": "acme", "username": "acme"}, headers=admin)
    assert c.status_code == 201 and c.json()["consultancy"]["code"] == "ACME"


def test_sql_injection_attempts_are_inert(client, admin, user_a):
    client.post("/api/employees", json=EMP, headers=user_a)
    for payload in ("' OR 1=1 --", "'; DROP TABLE employees; --", "%' UNION SELECT * FROM users --"):
        assert client.get("/api/employees", params={"q": payload}, headers=admin).json()["total"] == 0
    assert client.get("/api/employees", headers=admin).json()["total"] == 1
    assert client.post("/api/auth/login", json={"username": "admin' --", "password": "x"}).status_code == 401


def test_pagination_shape(client, cons_a):
    for i in range(5):
        client.post("/api/employees", json={**EMP, "full_name": f"E{i}"}, headers=cons_a)
    d = client.get("/api/employees", params={"page": 2, "page_size": 2}, headers=cons_a).json()
    assert (d["page"], d["page_size"], d["total"], d["total_pages"], len(d["items"])) == (2, 2, 5, 3, 2)
    assert client.get("/api/employees", params={"page_size": 1000}, headers=cons_a).status_code == 422
