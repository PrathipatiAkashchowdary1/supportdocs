"""Audit log viewer: readable labels, filters, facets, CSV export."""
import csv
import io
from datetime import UTC, datetime

from app.models import AuditLog

URL = "/api/audit-logs"


def rows(client, h, **params):
    r = client.get(URL, headers=h, params={"page_size": 100, **params})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def actions(client, h, **params):
    return [x["action"] for x in rows(client, h, **params)]


def seed_activity(client, admin, cons_a):
    """A realistic mix: failed sign-in, employees, a settings change."""
    client.post("/api/auth/login", json={"username": "cons_a", "password": "wrong"}, headers={"User-Agent": "pytest-agent"})
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Asha Rao"}).json()["id"]
    client.patch(f"/api/employees/{eid}", headers=cons_a, json={"phone": "123"})
    client.put("/api/settings", headers=admin, json={"values": {"notifications.coalesce_minutes": 5}})
    return eid


def test_admin_only(client, admin, cons_a, user_a):
    for h in (cons_a, user_a):
        for path in (URL, f"{URL}/facets", f"{URL}/export"):
            assert client.get(path, headers=h).status_code == 403, path
    for path in (URL, f"{URL}/facets", f"{URL}/export"):
        assert client.get(path).status_code == 401


def test_entries_carry_label_category_attention_and_user_agent(client, admin, cons_a, db):
    seed_activity(client, admin, cons_a)
    db.add(AuditLog(action="BRAND_NEW_THING", entity_type="widget", entity_id="7"))
    db.commit()
    by = {x["action"]: x for x in rows(client, admin)}
    failed = by["LOGIN_FAILED"]
    assert (failed["category"], failed["label"], failed["attention"]) == ("security", "Failed sign-in", True)
    assert failed["user_agent"] == "pytest-agent" and failed["user_id"] is None
    assert (by["EMPLOYEE_UPDATED"]["category"], by["EMPLOYEE_UPDATED"]["attention"]) == ("people", False)
    assert by["EMPLOYEE_UPDATED"]["old_values"] == {"phone": None} and by["EMPLOYEE_UPDATED"]["new_values"] == {"phone": "123"}
    unknown = by["BRAND_NEW_THING"]  # a future action still shows up, readably
    assert (unknown["category"], unknown["label"], unknown["attention"]) == ("other", "Brand new thing", False)


def test_filters(client, admin, cons_a, db):
    eid = seed_activity(client, admin, cons_a)
    db.add(AuditLog(action="BRAND_NEW_THING"))
    db.commit()

    assert {x["category"] for x in rows(client, admin, category="security")} == {"security"}
    assert set(actions(client, admin, category="other")) == {"BRAND_NEW_THING"}
    assert client.get(URL, headers=admin, params={"category": "nope"}).status_code == 422
    assert set(actions(client, admin, action="EMPLOYEE_CREATED, EMPLOYEE_UPDATED")) == {"EMPLOYEE_CREATED", "EMPLOYEE_UPDATED"}

    attention = set(actions(client, admin, attention=True))
    assert "LOGIN_FAILED" in attention and "SETTINGS_UPDATED" in attention and "EMPLOYEE_CREATED" not in attention

    # a single record's whole history
    assert set(actions(client, admin, entity_type="employee", entity_id=str(eid))) == {"EMPLOYEE_CREATED", "EMPLOYEE_UPDATED"}
    # by person, by free-text search (user name, record id, partial action)
    cons_id = next(x["user_id"] for x in rows(client, admin) if x["username"] == "cons_a")
    assert {x["username"] for x in rows(client, admin, user_id=cons_id)} == {"cons_a"}
    assert "EMPLOYEE_CREATED" in actions(client, admin, q="cons_a")
    assert set(actions(client, admin, q=str(eid))) >= {"EMPLOYEE_CREATED"}
    assert "SETTINGS_UPDATED" in actions(client, admin, q="settings_upd")
    assert actions(client, admin, q="no-such-thing-anywhere") == []
    # values recorded with the entry are searchable too: the name tried in a failed sign-in, or an edited value
    client.post("/api/auth/login", json={"username": "intruder", "password": "x"})
    assert actions(client, admin, q="intruder") == ["LOGIN_FAILED"]
    assert "EMPLOYEE_CREATED" in actions(client, admin, q="Asha")
    # filters combine (AND)
    assert set(actions(client, admin, category="people", user_id=cons_id)) == {"EMPLOYEE_CREATED", "EMPLOYEE_UPDATED"}
    assert actions(client, admin, category="security", entity_type="employee") == []


def test_dates_are_whole_days_in_the_viewers_time_zone(client, admin, db):
    db.add(AuditLog(action="MARKER", created_at=datetime(2026, 3, 10, 22, 30, tzinfo=UTC)))  # 11 Mar 04:00 in India (UTC+5:30)
    db.commit()
    day = lambda d, tz: actions(client, admin, date_from=d, date_to=d, tz_offset=tz, action="MARKER")  # noqa: E731
    assert day("2026-03-10", 0) == ["MARKER"] and day("2026-03-11", 0) == []
    assert day("2026-03-11", 330) == ["MARKER"] and day("2026-03-10", 330) == []
    assert day("2026-03-10", -480) == ["MARKER"]  # US Pacific: 10 Mar 14:30
    assert actions(client, admin, date_from="2026-03-11", action="MARKER") == []
    assert client.get(URL, headers=admin, params={"tz_offset": 99999}).status_code == 422


def test_facets_only_offer_what_exists(client, admin, cons_a, db):
    seed_activity(client, admin, cons_a)
    db.add(AuditLog(action="BRAND_NEW_THING"))
    db.commit()
    f = client.get(f"{URL}/facets", headers=admin).json()
    by = {a["action"]: a for a in f["actions"]}
    assert by["LOGIN_FAILED"]["label"] == "Failed sign-in" and by["LOGIN_FAILED"]["count"] == 1 and by["LOGIN_FAILED"]["attention"] is True
    assert "LETTER_GENERATED" not in by  # nothing like that happened
    cats = {c["id"]: c["count"] for c in f["categories"]}
    assert "documents" not in cats and cats["people"] == 2 and cats["other"] == 1 and "templates" not in cats
    assert sum(cats.values()) == f["total"]
    assert {u["username"] for u in f["users"]} >= {"admin", "cons_a"}


def _parse(resp):
    assert resp.content.startswith(b"\xef\xbb\xbf")  # BOM for Excel
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))


def test_export_matches_the_filter_and_is_audited(client, admin, cons_a):
    seed_activity(client, admin, cons_a)
    r = client.get(f"{URL}/export", headers=admin, params={"category": "people"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert 'filename="activity-log-' in r.headers["content-disposition"]
    table = _parse(r)
    assert table[0][:5] == ["time_utc", "user", "action", "description", "category"]
    assert {row[2] for row in table[1:]} == {"EMPLOYEE_CREATED", "EMPLOYEE_UPDATED"}
    assert len(table) - 1 == int(r.headers["x-export-rows"]) == len(rows(client, admin, category="people"))
    assert r.headers["x-export-truncated"] == "false"
    assert table[1][3] in ("Added an employee", "Updated an employee")

    logged = next(x for x in rows(client, admin) if x["action"] == "AUDIT_EXPORTED")  # exporting is itself on the record
    assert logged["username"] == "admin" and logged["attention"] is True
    assert logged["new_values"]["rows"] == 2 and logged["new_values"]["filters"] == {"category": "people"}


def test_export_neutralises_spreadsheet_formulas(client, admin, cons_a):
    client.post("/api/auth/login", json={"username": "cons_a", "password": "x"}, headers={"User-Agent": "=HYPERLINK(\"http://evil\")"})
    table = _parse(client.get(f"{URL}/export", headers=admin, params={"action": "LOGIN_FAILED"}))
    agent = table[1][table[0].index("user_agent")]
    assert agent.startswith("'=HYPERLINK")  # shown as text, never executed by Excel/Sheets


def test_export_is_capped_and_says_so(client, admin, cons_a, monkeypatch):
    from app.routers import audit_logs

    seed_activity(client, admin, cons_a)
    monkeypatch.setattr(audit_logs, "EXPORT_LIMIT", 2)
    r = client.get(f"{URL}/export", headers=admin)
    assert r.headers["x-export-truncated"] == "true" and r.headers["x-export-rows"] == "2" and len(_parse(r)) == 3
