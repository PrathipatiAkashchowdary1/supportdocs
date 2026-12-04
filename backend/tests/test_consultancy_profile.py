"""The signed-in consultancy's own profile: /api/consultancies/me."""
from tests.test_documents import _setup_request

URL = "/api/consultancies/me"


def titles(client, h, **params):
    return [n["title"] for n in client.get("/api/notifications", headers=h, params={"page_size": 100, **params}).json()["items"]]


def test_only_a_consultancy_can_use_it(client, admin, user_a, cons_a):
    assert client.get(URL, headers=cons_a).status_code == 200
    for h in (admin, user_a):
        assert client.get(URL, headers=h).status_code == 403
        assert client.patch(URL, headers=h, json={"contact_name": "X"}).status_code == 403
    assert client.get(URL).status_code == 401


def test_profile_shows_own_details_and_usage(client, admin, cons_a, cons_b, company, template):
    p = client.get(URL, headers=cons_a).json()
    assert p["name"] == "Cons_A" and p["code"] == "CONS_A" and p["username"] == "cons_a" and p["is_active"] is True
    assert (p["employees"], p["open_requests"], p["documents"]) == (0, 0, 0)
    assert p["last_login_at"] is not None  # they just signed in

    _setup_request(client, cons_a, admin, company, template)
    p = client.get(URL, headers=cons_a).json()
    assert (p["employees"], p["open_requests"]) == (1, 1)
    # another consultancy's numbers and identity are never mixed in
    other = client.get(URL, headers=cons_b).json()
    assert other["username"] == "cons_b" and (other["employees"], other["open_requests"]) == (0, 0)
    assert "user_id" not in p and "password_hash" not in str(p)


def test_contact_details_can_be_edited_cleared_and_are_audited(client, admin, cons_a):
    r = client.patch(URL, headers=cons_a, json={"contact_name": "Ravi Kumar", "contact_phone": "+91 99999 00000",
                                                "contact_email": "ravi@example.com", "address": "12 Main Road"})
    assert r.status_code == 200
    got = client.get(URL, headers=cons_a).json()
    assert (got["contact_name"], got["contact_email"], got["address"]) == ("Ravi Kumar", "ravi@example.com", "12 Main Road")
    # partial update leaves the rest alone, and a field can be cleared
    client.patch(URL, headers=cons_a, json={"contact_phone": None})
    got = client.get(URL, headers=cons_a).json()
    assert got["contact_phone"] is None and got["contact_name"] == "Ravi Kumar"
    # the admin sees the same data on their consultancies list
    row = next(c for c in client.get("/api/consultancies", headers=admin).json()["items"] if c["username"] == "cons_a")
    assert row["contact_email"] == "ravi@example.com"
    logs = client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]
    assert [x["action"] for x in logs].count("CONSULTANCY_PROFILE_UPDATED") == 2


def test_name_and_status_are_admin_only_but_resending_them_is_fine(client, admin, cons_a):
    for body in ({"name": "Renamed Ltd"}, {"is_active": False}):
        r = client.patch(URL, headers=cons_a, json=body)
        assert r.status_code == 403 and r.json()["error"]["code"] == "FIELD_LOCKED", body
    assert client.get(URL, headers=cons_a).json()["name"] == "Cons_A"  # nothing changed
    # a form that re-sends the unchanged values still works
    ok = client.patch(URL, headers=cons_a, json={"name": "Cons_A", "is_active": True, "contact_name": "Ravi"})
    assert ok.status_code == 200 and ok.json()["contact_name"] == "Ravi"
    # the admin keeps full control
    cid = client.get(URL, headers=cons_a).json()["id"]
    assert client.patch(f"/api/consultancies/{cid}", headers=admin, json={"name": "Renamed Ltd"}).status_code == 200
    assert client.get(URL, headers=cons_a).json()["name"] == "Renamed Ltd"


def test_invalid_input_is_rejected(client, cons_a):
    assert client.patch(URL, headers=cons_a, json={"contact_email": "not-an-email"}).status_code == 422
    assert client.get(URL, headers=cons_a).json()["contact_email"] is None


def test_admins_are_told_once_and_only_about_real_changes(client, admin, cons_a):
    client.post("/api/notifications/read-all", headers=admin)
    client.patch(URL, headers=cons_a, json={"contact_name": "Same"})
    client.patch(URL, headers=cons_a, json={"contact_name": "Same"})  # nothing changed
    client.patch(URL, headers=cons_a, json={"contact_phone": "123"})
    unread = titles(client, admin, unread_only=True)
    assert unread == ["Consultancy profile updated"]  # collapsed into one
    n = client.get("/api/notifications", headers=admin, params={"unread_only": True}).json()["items"][0]
    assert n["link"] == "consultancies" and "contact phone" in n["message"]
    assert titles(client, cons_a, unread_only=True).count("Consultancy profile updated") == 0  # not told about themselves
