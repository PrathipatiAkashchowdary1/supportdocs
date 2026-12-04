"""Onboarding: welcome-tour / checklist flags, and a getting-started checklist that completes itself from real data."""
from pathlib import Path

from tests.test_documents import _setup_request

URL = "/api/onboarding"


def get(client, h):
    r = client.get(URL, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def done(client, h):
    return {i["id"]: i["done"] for i in get(client, h)["checklist"]}


def fake_pdf(monkeypatch):
    from app.services import documents

    def convert(_docx: Path, pdf: Path) -> None:
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", convert)


def approve_and_generate(client, admin, rid):
    assert client.post(f"/api/letter-requests/{rid}/approve", headers=admin).status_code == 200
    assert client.post(f"/api/letter-requests/{rid}/generate", headers=admin).status_code == 201


# ------------------------------------------------------------------ flags
def test_requires_sign_in(client):
    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"tour_done": True}).status_code == 401


def test_each_role_gets_its_own_checklist(client, admin, cons_a, user_a):
    assert [i["id"] for i in get(client, admin)["checklist"]] == ["companies", "templates", "accounts", "settings", "review", "document"]
    assert [i["id"] for i in get(client, cons_a)["checklist"]] == ["contact", "employee", "term", "assigned", "request", "document"]
    assert [i["id"] for i in get(client, user_a)["checklist"]] == ["profile", "term", "assigned", "request", "document"]
    first = get(client, user_a)["checklist"][0]
    assert set(first) == {"id", "title", "description", "done", "link", "cta", "optional", "waiting"}


def test_tour_and_checklist_flags_are_per_person_and_reversible(client, admin, cons_a, user_a):
    s = get(client, user_a)
    assert s["tour_done"] is False and s["checklist_dismissed"] is False
    assert client.put(URL, headers=user_a, json={"tour_done": True}).json()["tour_done"] is True
    assert client.put(URL, headers=user_a, json={"checklist_dismissed": True}).json()["checklist_dismissed"] is True
    s = get(client, user_a)
    assert s["tour_done"] is True and s["checklist_dismissed"] is True
    # nobody else is affected
    for h in (admin, cons_a):
        assert get(client, h)["tour_done"] is False and get(client, h)["checklist_dismissed"] is False
    # an empty update changes nothing; either flag can be reset (replay the tour, bring the checklist back)
    assert client.put(URL, headers=user_a, json={}).json()["tour_done"] is True
    s = client.put(URL, headers=user_a, json={"tour_done": False, "checklist_dismissed": False}).json()
    assert s["tour_done"] is False and s["checklist_dismissed"] is False


# ------------------------------------------------------------------ employee
def test_employee_checklist_completes_from_real_data(client, admin, user_a, company, template, monkeypatch):
    fake_pdf(monkeypatch)
    s = get(client, user_a)
    assert s["progress"] == {"done": 0, "total": 5} and not any(i["done"] for i in s["checklist"])
    assigned = next(i for i in s["checklist"] if i["id"] == "assigned")
    assert assigned["waiting"] is True and assigned["link"] is None  # only an admin can do this one

    eid = client.post("/api/employees", headers=user_a, json={"full_name": "Meera Nair", "email": "m@example.com"}).json()["id"]
    assert done(client, user_a)["profile"] is False  # created, but the essentials are not all there
    client.patch(f"/api/employees/{eid}", headers=user_a, json={"phone": "123", "gender": "Female", "date_of_birth": "1997-06-12", "address": "Pune"})
    assert done(client, user_a)["profile"] is True

    tid = client.post(f"/api/employees/{eid}/terms", headers=user_a, json={"designation": "QA"}).json()["id"]
    assert done(client, user_a)["term"] is False  # no joining date yet
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=user_a, json={"joining_date": "2024-03-01", "leaving_date": "2025-02-28"})
    assert done(client, user_a)["term"] is True and done(client, user_a)["assigned"] is False

    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"], "employee_code": "E1"})
    assert done(client, user_a)["assigned"] is True

    r = client.post("/api/letter-requests", headers=user_a, json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"})
    assert done(client, user_a)["request"] is True and done(client, user_a)["document"] is False
    approve_and_generate(client, admin, r.json()["id"])
    s = get(client, user_a)
    assert done(client, user_a)["document"] is True and s["progress"] == {"done": 5, "total": 5}


def test_one_employees_data_never_counts_for_another(client, admin, user_a, user_b):
    client.post("/api/employees", headers=user_b, json={"full_name": "Other", "email": "o@example.com", "phone": "1", "gender": "Male",
                                                         "date_of_birth": "1990-01-01", "address": "x"})
    assert done(client, user_b)["profile"] is True and done(client, user_a)["profile"] is False


# ------------------------------------------------------------------ consultancy
def test_consultancy_checklist_completes_from_real_data(client, admin, cons_a, cons_b, company, template, monkeypatch):
    fake_pdf(monkeypatch)
    assert get(client, cons_a)["progress"] == {"done": 0, "total": 6}

    client.patch("/api/consultancies/me", headers=cons_a, json={"contact_name": "Ravi", "contact_email": "r@example.com"})
    assert done(client, cons_a)["contact"] is False  # phone still missing
    client.patch("/api/consultancies/me", headers=cons_a, json={"contact_phone": "+91 1"})
    assert done(client, cons_a)["contact"] is True

    # another consultancy doing the same things does not complete these for us
    other = client.post("/api/employees", headers=cons_b, json={"full_name": "Theirs"}).json()["id"]
    client.post(f"/api/employees/{other}/terms", headers=cons_b, json={"designation": "Dev"})
    assert done(client, cons_a)["employee"] is False and done(client, cons_a)["term"] is False

    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Asha Rao"}).json()["id"]
    assert done(client, cons_a)["employee"] is True and done(client, cons_a)["term"] is False
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a,
                      json={"designation": "Dev", "joining_date": "2024-01-01", "leaving_date": "2025-01-01"}).json()["id"]
    assert done(client, cons_a)["term"] is True and done(client, cons_a)["assigned"] is False
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"company_id": company["id"], "employee_code": "E1"})
    assert done(client, cons_a)["assigned"] is True

    r = client.post("/api/letter-requests", headers=cons_a, json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"})
    assert done(client, cons_a)["request"] is True and done(client, cons_b)["request"] is False
    approve_and_generate(client, admin, r.json()["id"])
    assert done(client, cons_a)["document"] is True and get(client, cons_a)["progress"] == {"done": 6, "total": 6}


# ------------------------------------------------------------------ admin
def test_admin_checklist_completes_from_real_data(client, admin, cons_a, company, template, monkeypatch):
    fake_pdf(monkeypatch)
    # the fixtures already created a company and a template; nothing else has happened yet
    d = done(client, admin)
    assert d["companies"] is True and d["templates"] is True
    assert (d["accounts"], d["review"], d["document"], d["settings"]) == (True, False, False, False)  # cons_a is a non-admin account

    s = get(client, admin)
    assert next(i for i in s["checklist"] if i["id"] == "settings")["optional"] is True
    assert s["progress"] == {"done": 3, "total": 5}  # the optional settings step is not counted

    _, _, req = _setup_request(client, cons_a, admin, company, template)
    assert done(client, admin)["review"] is False  # a request exists, but nobody has decided on it
    client.post(f"/api/letter-requests/{req['id']}/approve", headers=admin)
    assert done(client, admin)["review"] is True and done(client, admin)["document"] is False
    client.post(f"/api/letter-requests/{req['id']}/generate", headers=admin)
    assert done(client, admin)["document"] is True and get(client, admin)["progress"] == {"done": 5, "total": 5}

    client.put("/api/settings", headers=admin, json={"values": {"notifications.coalesce_minutes": 5}})
    s = get(client, admin)
    assert done(client, admin)["settings"] is True and s["progress"] == {"done": 5, "total": 5}


def test_fresh_admin_has_nothing_done(client, admin):
    s = get(client, admin)
    assert s["progress"] == {"done": 0, "total": 5} and not any(i["done"] for i in s["checklist"])
