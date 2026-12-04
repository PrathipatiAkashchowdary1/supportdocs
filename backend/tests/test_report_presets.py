"""Saved report presets: private per person, validated, limited."""
from app.routers import report_presets

URL = "/api/reports/presets"
LAST_MONTH = {"period": "last_month", "letter_type": "Experience Letter", "status": "GENERATED"}


def save(client, h, name="Monthly experience letters", filters=None):
    return client.post(URL, headers=h, json={"name": name, "filters": filters or LAST_MONTH})


def test_requires_sign_in(client):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json={"name": "x", "filters": {}}).status_code == 401


def test_save_list_update_delete(client, cons_a):
    r = save(client, cons_a)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["name"] == "Monthly experience letters" and p["filters"]["period"] == "last_month" and p["filters"]["status"] == "GENERATED"
    assert p["filters"]["date_from"] is None  # a relative period stores no fixed dates

    save(client, cons_a, "Alpha", {"period": "all"})
    assert [x["name"] for x in client.get(URL, headers=cons_a).json()] == ["Alpha", "Monthly experience letters"]  # by name

    r = client.patch(f"{URL}/{p['id']}", headers=cons_a, json={"name": "  Renamed   preset "})
    assert r.status_code == 200 and r.json()["name"] == "Renamed preset" and r.json()["filters"]["period"] == "last_month"
    r = client.patch(f"{URL}/{p['id']}", headers=cons_a, json={"filters": {"period": "custom", "date_from": "2026-01-01", "date_to": "2026-03-31"}})
    assert r.json()["filters"]["date_from"] == "2026-01-01" and r.json()["name"] == "Renamed preset" and r.json()["filters"]["status"] is None

    assert client.delete(f"{URL}/{p['id']}", headers=cons_a).status_code == 204
    assert [x["name"] for x in client.get(URL, headers=cons_a).json()] == ["Alpha"]
    assert client.delete(f"{URL}/{p['id']}", headers=cons_a).status_code == 404


def test_presets_are_private(client, cons_a, cons_b, admin):
    mine = save(client, cons_a).json()
    assert client.get(URL, headers=cons_b).json() == [] and client.get(URL, headers=admin).json() == []
    assert client.patch(f"{URL}/{mine['id']}", headers=cons_b, json={"name": "Stolen"}).status_code == 404
    assert client.delete(f"{URL}/{mine['id']}", headers=cons_b).status_code == 404
    assert client.get(URL, headers=cons_a).json()[0]["name"] == "Monthly experience letters"
    assert save(client, cons_b).status_code == 201  # the same name is fine for someone else


def test_names_are_unique_per_person_ignoring_case(client, cons_a):
    assert save(client, cons_a, "Board pack").status_code == 201
    dup = save(client, cons_a, "board   PACK")
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "PRESET_EXISTS"
    other = save(client, cons_a, "Other").json()
    assert client.patch(f"{URL}/{other['id']}", headers=cons_a, json={"name": "BOARD PACK"}).status_code == 409
    assert client.patch(f"{URL}/{other['id']}", headers=cons_a, json={"name": "other"}).status_code == 200  # own name, other case


def test_limit(client, cons_a, monkeypatch):
    monkeypatch.setattr(report_presets, "MAX_PRESETS", 2)
    assert save(client, cons_a, "One").status_code == 201 and save(client, cons_a, "Two").status_code == 201
    r = save(client, cons_a, "Three")
    assert r.status_code == 409 and r.json()["error"]["code"] == "PRESET_LIMIT"


def test_filters_are_validated(client, cons_a):
    bad = [
        {"period": "next_week"},
        {"period": "custom"},  # needs a date
        {"period": "custom", "date_from": "2026-05-01", "date_to": "2026-04-01"},
        {"status": "BOGUS"},
        {"period": "all", "surprise": 1},
        {"consultancy_id": 0},
    ]
    for f in bad:
        assert save(client, cons_a, "Bad", f).status_code == 422, f
    assert client.post(URL, headers=cons_a, json={"name": "   ", "filters": {}}).status_code == 422
    assert client.post(URL, headers=cons_a, json={"name": "x" * 61, "filters": {}}).status_code == 422
    assert client.get(URL, headers=cons_a).json() == []
    # blank optional filters are treated as "not set"
    ok = save(client, cons_a, "Blanks", {"period": "all", "letter_type": " ", "status": ""}).json()
    assert ok["filters"]["letter_type"] is None and ok["filters"]["status"] is None


def test_only_administrators_keep_a_consultancy_filter(client, admin, cons_a, db):
    mine = save(client, cons_a, "Mine", {"period": "all", "consultancy_id": 1}).json()
    assert mine["filters"]["consultancy_id"] is None
    assert save(client, admin, "Admin view", {"period": "all", "consultancy_id": 1}).json()["filters"]["consultancy_id"] == 1
