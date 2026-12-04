from datetime import timedelta

from app.core.security import create_access_token
from app.models import Role
from tests.conftest import PASSWORD, login, make_user


def test_valid_login_and_me(client, db):
    make_user(db, "alice", Role.USER)
    h = login(client, "alice")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["username"] == "alice" and me["role"] == "USER" and "password_hash" not in me


def test_invalid_password(client, db):
    make_user(db, "alice", Role.USER)
    r = client.post("/api/auth/login", json={"username": "alice", "password": "wrong"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    r = client.post("/api/auth/login", json={"username": "nobody", "password": "x"})
    assert r.status_code == 401  # same response for unknown users


def test_disabled_user_cannot_login_or_use_token(client, db, admin):
    u = make_user(db, "bob", Role.USER)
    h = login(client, "bob")
    uid = u.id
    assert client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.post("/api/auth/login", json={"username": "bob", "password": PASSWORD}).status_code == 403
    # the open session is ended (401 sends the app back to the sign-in screen, where the disabled message is shown)
    ended = client.get("/api/auth/me", headers=h)
    assert ended.status_code == 401 and ended.json()["error"]["code"] == "SESSION_ENDED"


def test_expired_and_garbage_jwt(client, db):
    u = make_user(db, "alice", Role.USER)
    expired = create_access_token(u.id, "USER", timedelta(seconds=-5))
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "TOKEN_EXPIRED"
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_unauthorized_access(client):
    for path in ("/api/employees", "/api/letters", "/api/letter-requests", "/api/users", "/api/auth/me"):
        assert client.get(path).status_code == 401


def test_role_comes_from_database_not_token(client, db):
    u = make_user(db, "alice", Role.USER)
    forged = create_access_token(u.id, "ADMIN")  # token claims ADMIN
    assert client.get("/api/users", headers={"Authorization": f"Bearer {forged}"}).status_code == 403


def test_must_change_password_flow(client, db):
    make_user(db, "carol", Role.USER, must_change=True)
    h = login(client, "carol")
    assert client.get("/api/employees", headers=h).json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    assert client.post("/api/auth/change-password", headers=h,
                       json={"current_password": PASSWORD, "new_password": "short"}).status_code == 422
    ok = client.post("/api/auth/change-password", headers=h,
                     json={"current_password": PASSWORD, "new_password": "BrandNewPass99"})
    assert ok.status_code == 200
    assert client.get("/api/employees", headers=h).status_code == 200


def test_login_rate_limit(client, db, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "login_rate_limit_per_minute", 3)
    codes = [client.post("/api/auth/login", json={"username": "x", "password": "y"}).status_code for _ in range(5)]
    assert codes[-1] == 429


def test_security_headers_and_error_format(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    body = client.get("/api/nope").json()
    assert body["success"] is False and "code" in body["error"]
