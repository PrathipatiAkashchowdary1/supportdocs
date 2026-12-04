"""Admin user management: session revocation, safeguards, consultancy consistency, list filters, summary, detail."""
from datetime import UTC, datetime, timedelta

from tests.conftest import PASSWORD, login

URL = "/api/users"


def uid(client, admin, username):
    return next(u["id"] for u in client.get(URL, headers=admin, params={"q": username}).json()["items"] if u["username"] == username)


def me(client, h):
    return client.get("/api/auth/me", headers=h)


# ------------------------------------------------------------------ sessions
def test_password_reset_ends_existing_sessions(client, admin, user_a):
    assert me(client, user_a).status_code == 200
    r = client.patch(f"{URL}/{uid(client, admin, 'user_a')}", headers=admin, json={"reset_password": True}).json()
    old = me(client, user_a)
    assert old.status_code == 401 and old.json()["error"]["code"] == "SESSION_ENDED"
    # the new temporary password works, and the fresh sign-in is not affected
    fresh = login(client, "user_a", r["credentials"]["temporary_password"])
    assert me(client, fresh).status_code == 200


def test_disabling_ends_sessions_and_re_enabling_does_not_revive_them(client, admin, user_a):
    i = uid(client, admin, "user_a")
    client.patch(f"{URL}/{i}", headers=admin, json={"is_active": False})
    assert me(client, user_a).status_code == 401
    assert client.post("/api/auth/login", json={"username": "user_a", "password": PASSWORD}).status_code == 403
    client.patch(f"{URL}/{i}", headers=admin, json={"is_active": True})
    assert me(client, user_a).status_code == 401  # the old token stays dead
    assert me(client, login(client, "user_a")).status_code == 200


def test_role_change_ends_sessions(client, admin, user_b):
    client.patch(f"{URL}/{uid(client, admin, 'user_b')}", headers=admin, json={"role": "ADMIN"})
    assert me(client, user_b).status_code == 401
    assert client.get(URL, headers=login(client, "user_b")).status_code == 200  # now an admin


def _legacy_token(user_id: int) -> dict:
    """A token issued before session versions existed: no ``ver`` claim at all."""
    import jwt

    from app.core.config import get_settings

    cfg = get_settings()
    claims = {"sub": str(user_id), "role": "USER", "exp": datetime.now(UTC) + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(claims, cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)}"}


def test_sign_out_everywhere_is_explicit_audited_and_never_automatic_for_no_op_edits(client, admin, user_a):
    i = uid(client, admin, "user_a")
    legacy = _legacy_token(i)
    assert me(client, legacy).status_code == 200  # old tokens keep working until the account's session version changes

    client.patch(f"{URL}/{i}", headers=admin, json={"is_active": True})  # no actual change: nothing is revoked
    assert me(client, user_a).status_code == 200 and me(client, legacy).status_code == 200
    assert client.patch(f"{URL}/{i}", headers=admin, json={"revoke_sessions": True}).status_code == 200
    assert me(client, user_a).status_code == 401 and me(client, legacy).status_code == 401
    actions = [x["action"] for x in client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]]
    assert actions.count("SESSIONS_REVOKED") == 1


def test_admins_cannot_lock_themselves_out(client, admin):
    mine = uid(client, admin, "admin")
    for body, code in (
        ({"reset_password": True}, "CANNOT_RESET_OWN_PASSWORD"), ({"revoke_sessions": True}, "CANNOT_REVOKE_OWN_SESSIONS"),
        ({"is_active": False}, "CANNOT_DISABLE_SELF"), ({"role": "USER"}, "CANNOT_CHANGE_OWN_ROLE"),
    ):
        r = client.patch(f"{URL}/{mine}", headers=admin, json=body)
        assert r.status_code == 400 and r.json()["error"]["code"] == code, body
    assert me(client, admin).status_code == 200


def test_consultancy_login_and_record_stay_in_step(client, admin, cons_a):
    i = uid(client, admin, "cons_a")
    row = lambda: next(c for c in client.get("/api/consultancies", headers=admin).json()["items"] if c["username"] == "cons_a")  # noqa: E731
    client.patch(f"{URL}/{i}", headers=admin, json={"is_active": False})
    assert row()["is_active"] is False and me(client, cons_a).status_code == 401
    client.patch(f"{URL}/{i}", headers=admin, json={"is_active": True})
    assert row()["is_active"] is True
    # and the other direction: disabling from the Consultancies page ends sessions too
    fresh = login(client, "cons_a")
    client.patch(f"/api/consultancies/{row()['id']}", headers=admin, json={"is_active": False})
    assert me(client, fresh).status_code == 401


# ------------------------------------------------------------------ list, summary, detail
def test_list_filters_sorting_and_profiles(client, admin, user_a, cons_a):
    client.post("/api/employees", headers=user_a, json={"full_name": "Asha Rao"})
    created = client.post(URL, headers=admin, json={"username": "fresh_one", "role": "USER"}).json()["user"]
    assert created["must_change_password"] is True

    items = {u["username"]: u for u in client.get(URL, headers=admin, params={"page_size": 100}).json()["items"]}
    assert items["user_a"]["profile"]["kind"] == "employee" and items["user_a"]["profile"]["name"] == "Asha Rao"
    assert items["cons_a"]["profile"]["kind"] == "consultancy" and items["cons_a"]["profile"]["name"] == "Cons_A"
    assert items["admin"]["profile"] is None and "token_version" not in items["admin"]

    names = lambda **p: {u["username"] for u in client.get(URL, headers=admin, params={"page_size": 100, **p}).json()["items"]}  # noqa: E731
    assert names(never_signed_in=True) == {"fresh_one"}
    assert names(pending=True) == {"fresh_one"}
    assert names(role="CONSULTANCY") == {"cons_a"} and names(q="USER_") == {"user_a"}
    client.patch(f"{URL}/{uid(client, admin, 'user_a')}", headers=admin, json={"is_active": False})
    assert names(is_active=False) == {"user_a"} and "user_a" not in names(is_active=True)
    assert names(pending=True) == {"fresh_one"}
    ordered = [u["username"] for u in client.get(URL, headers=admin, params={"sort": "username", "page_size": 100}).json()["items"]]
    assert ordered == sorted(ordered)
    assert client.get(URL, headers=admin, params={"sort": "nonsense"}).status_code == 422


def test_summary_counts(client, admin, user_a, cons_a):
    client.post(URL, headers=admin, json={"username": "fresh_one", "role": "USER"})
    client.patch(f"{URL}/{uid(client, admin, 'user_a')}", headers=admin, json={"is_active": False})
    s = client.get(f"{URL}/summary", headers=admin).json()
    assert s == {"total": 4, "active": 3, "disabled": 1, "admins": 1, "individuals": 2, "consultancies": 1, "pending": 1, "never_signed_in": 1}


def test_detail_shows_profile_activity_and_account_history(client, admin, cons_a):
    i = uid(client, admin, "cons_a")
    client.post("/api/auth/login", json={"username": "cons_a", "password": "nope"})
    client.post("/api/auth/login", json={"username": "cons_a", "password": "nope"})
    client.post("/api/employees", headers=cons_a, json={"full_name": "Asha"})
    client.patch(f"{URL}/{i}", headers=admin, json={"reset_password": True})

    d = client.get(f"{URL}/{i}", headers=admin).json()
    assert d["username"] == "cons_a" and d["is_self"] is False and d["profile"]["kind"] == "consultancy"
    assert d["signins_30d"] == 1 and d["failed_signins_30d"] == 2
    assert "Added an employee" in [a["label"] for a in d["recent_activity"]]
    events = [(e["action"], e["actor"]) for e in d["account_events"]]
    assert ("PASSWORD_RESET", "admin") in events
    assert client.get(f"{URL}/{uid(client, admin, 'admin')}", headers=admin).json()["is_self"] is True
    assert client.get(f"{URL}/99999", headers=admin).status_code == 404


def test_everything_is_admin_only(client, admin, cons_a, user_a):
    i = uid(client, admin, "user_a")
    for h in (cons_a, user_a):
        for method, path in (("get", URL), ("get", f"{URL}/summary"), ("get", f"{URL}/{i}")):
            assert getattr(client, method)(path, headers=h).status_code == 403, path
        assert client.patch(f"{URL}/{i}", headers=h, json={"revoke_sessions": True}).status_code == 403
