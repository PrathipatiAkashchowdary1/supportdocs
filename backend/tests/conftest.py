import os
import tempfile
from io import BytesIO

_TMP = tempfile.mkdtemp(prefix="hr_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-test-secret-key-0123456789"
os.environ["STORAGE_PATH"] = f"{_TMP}/storage"
os.environ["LOGIN_RATE_LIMIT_PER_MINUTE"] = "1000"

import pytest  # noqa: E402
from docx import Document  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.database.session import Base, get_engine, session_factory  # noqa: E402
from app.main import app  # noqa: E402
from app.middleware.security import login_limiter  # noqa: E402
from app.models import Consultancy, Role, User  # noqa: E402

PASSWORD = "Passw0rd!123"


@pytest.fixture(autouse=True)
def fresh_db():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    login_limiter.reset()
    from app.services import app_settings, plans

    app_settings.invalidate()
    plans.invalidate()
    yield
    app_settings.invalidate()
    plans.invalidate()


@pytest.fixture(autouse=True)
def _plans_exempt_unless_marked(request, monkeypatch):
    """Tests written before registration plans existed request letters for employees that never paid. They keep the old
    behaviour (no plan limits); tests marked ``plans`` exercise the real payment / plan checks."""
    if request.node.get_closest_marker("plans") is None:
        from app.routers import requests as requests_router

        monkeypatch.setattr(requests_router.plans, "check_request", lambda *a, **k: None)


@pytest.fixture
def db():
    with session_factory()() as s:
        yield s


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


def make_user(db, username, role, active=True, must_change=False, consultancy=False):
    u = User(username=username, password_hash=hash_password(PASSWORD), role=role,
             is_active=active, must_change_password=must_change)
    db.add(u)
    db.flush()
    if consultancy:
        db.add(Consultancy(name=username.title(), code=username.upper()[:30], user_id=u.id))
    db.commit()
    return u


def login(client, username, password=PASSWORD):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(db, client):
    make_user(db, "admin", Role.ADMIN)
    return login(client, "admin")


@pytest.fixture
def user_a(db, client):
    make_user(db, "user_a", Role.USER)
    return login(client, "user_a")


@pytest.fixture
def user_b(db, client):
    make_user(db, "user_b", Role.USER)
    return login(client, "user_b")


@pytest.fixture
def cons_a(db, client):
    make_user(db, "cons_a", Role.CONSULTANCY, consultancy=True)
    return login(client, "cons_a")


@pytest.fixture
def cons_b(db, client):
    make_user(db, "cons_b", Role.CONSULTANCY, consultancy=True)
    return login(client, "cons_b")


def docx_bytes(split_runs: bool = True, extra: str = "") -> bytes:
    """A template whose placeholders are split across runs (the tricky legacy case), plus header + table."""
    d = Document()
    p = d.add_paragraph()
    for part in ("Dear {{NA", "ME}}, you worked as {{ ", "ROLE}} from {{FROM_DATE}} to {{to_date}}.") if split_runs else (
        "Dear {{NAME}}, you worked as {{ROLE}} from {{FROM_DATE}} to {{to_date}}.",
    ):
        p.add_run(part)
    d.add_paragraph("Ref {{letter_number}} dated {{DATE}} " + extra)
    t = d.add_table(rows=1, cols=1)
    t.cell(0, 0).paragraphs[0].add_run("Company: {{company_name}}")
    d.sections[0].header.paragraphs[0].add_run("{{company_name}} HR")
    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


@pytest.fixture
def company(client, admin):
    r = client.post("/api/companies", json={"name": "VividOne", "code": "VIVID"}, headers=admin)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def template(client, admin, company):
    r = client.post(
        "/api/templates", headers=admin,
        data={"name": "Experience Letter", "letter_type": "Experience Letter", "company_id": company["id"]},
        files={"file": ("exp.docx", docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r.status_code == 201, r.text
    return r.json()
