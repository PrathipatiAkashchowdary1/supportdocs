"""Bulk employee export for administrators."""
import csv
import io

from openpyxl import load_workbook

from app.models import AuditLog
from app.routers import employee_export
from app.services import employee_import as imp

URL = "/api/employees/export"


def rows_csv(resp):
    assert resp.status_code == 200, resp.text
    return list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))


def add_people(client, admin, cons_a, cons_b, company):
    """Asha (consultancy A, two terms, one with the company), Ravi (A, no term), Meera (B), plus an individual user's employee."""
    a = client.post("/api/employees", headers=cons_a, json={
        "full_name": "Asha Rao", "email": "asha@example.org", "phone": "9876543210", "gender": "Female", "date_of_birth": "1995-03-14",
        "address": "12 MG Road", "designation": "Engineer"}).json()["id"]
    t1 = client.post(f"/api/employees/{a}/terms", headers=cons_a, json={
        "designation": "Junior Engineer", "joining_date": "2020-01-01", "leaving_date": "2021-12-31", "salary": "30000", "employment_type": "Full time"}).json()["id"]
    client.patch(f"/api/employees/{a}/terms/{t1}", headers=admin, json={"company_id": company["id"], "employee_code": "E-1"})
    client.post(f"/api/employees/{a}/terms", headers=cons_a, json={"designation": "Engineer", "joining_date": "2022-02-01", "salary": "45000.50"})
    client.post("/api/employees", headers=cons_a, json={"full_name": "Ravi Kumar", "employment_status": "INACTIVE"})
    client.post("/api/employees", headers=cons_b, json={"full_name": "Meera Iyer", "email": "meera@example.org"})
    return a


def test_admin_only(client, admin, cons_a, user_a):
    assert client.get(URL).status_code == 401
    for h in (cons_a, user_a):
        assert client.get(URL, headers=h).status_code == 403
        assert client.get(URL, headers=h, params={"format": "csv"}).status_code == 403


def test_one_row_per_term_across_all_consultancies(client, admin, cons_a, cons_b, company):
    add_people(client, admin, cons_a, cons_b, company)
    r = client.get(URL, headers=admin, params={"format": "csv"})
    rows = rows_csv(r)
    assert r.headers["X-Export-Rows"] == "4" and r.headers["X-Export-Truncated"] == "false"
    assert r.headers["Content-Disposition"].startswith('attachment; filename="employees-full-') and r.headers["Content-Disposition"].endswith('.csv"')
    assert [x["full_name"] for x in rows] == ["Asha Rao", "Asha Rao", "Ravi Kumar", "Meera Iyer"]
    first, second, ravi = rows[0], rows[1], rows[2]
    assert (first["term_number"], first["company"], first["employee_code"], first["joining_date"], first["leaving_date"]) == ("1", company["name"], "E-1", "2020-01-01", "2021-12-31")
    assert (second["term_number"], second["joining_date"], second["company"]) == ("2", "2022-02-01", "")
    assert first["designation"] == "Junior Engineer" and second["designation"] == "Engineer" and first["employment_type"] == "Full time"
    assert ravi["term_number"] == "" and ravi["employment_status"] == "INACTIVE" and ravi["joining_date"] == ""
    assert rows[0]["owner"] == rows[2]["owner"] != rows[3]["owner"]  # Asha and Ravi are consultancy A's, Meera is B's


def test_personal_data_is_opt_in_and_flagged(client, admin, cons_a, cons_b, company, db):
    add_people(client, admin, cons_a, cons_b, company)
    plain = rows_csv(client.get(URL, headers=admin, params={"format": "csv"}))
    assert not ({"date_of_birth", "address", "salary"} & set(plain[0]))
    full = rows_csv(client.get(URL, headers=admin, params={"format": "csv", "include_personal": "true"}))
    assert (full[0]["date_of_birth"], full[0]["address"], full[0]["salary"]) == ("1995-03-14", "12 MG Road", "30000.00")
    assert full[1]["salary"] == "45000.50"

    plain_log = db.query(AuditLog).filter_by(action="EMPLOYEES_EXPORTED").one()
    personal_log = db.query(AuditLog).filter_by(action="EMPLOYEES_EXPORTED_PERSONAL").one()
    assert plain_log.new_values["personal_data"] is False and personal_log.new_values["personal_data"] is True and personal_log.new_values["rows"] == 4
    listed = client.get("/api/audit-logs", headers=admin, params={"attention": "true"}).json()["items"]
    assert [x["label"] for x in listed if x["action"].startswith("EMPLOYEES_")] == ["Exported employees with personal data"]


def test_filters(client, admin, cons_a, cons_b, company, db):
    from app.models import Consultancy, User

    add_people(client, admin, cons_a, cons_b, company)
    cid = db.query(Consultancy).join(User, Consultancy.user_id == User.id).filter(User.username == "cons_a").one().id

    def names(**p):
        return [x["full_name"] for x in rows_csv(client.get(URL, headers=admin, params={"format": "csv", **p}))]

    assert names(consultancy_id=cid) == ["Asha Rao", "Asha Rao", "Ravi Kumar"]
    assert names(status="INACTIVE") == ["Ravi Kumar"]
    assert names(q="meera") == ["Meera Iyer"] and names(q="MEERA@example") == ["Meera Iyer"]
    assert names(company_id=company["id"]) == ["Asha Rao"]  # only the term at that company
    assert names(date_from="2000-01-01", date_to="2000-12-31") == []
    assert names(date_from="2000-01-01") != []
    assert client.get(URL, headers=admin, params={"date_from": "2026-02-01", "date_to": "2026-01-01"}).status_code == 422
    assert client.get(URL, headers=admin, params={"format": "pdf"}).status_code == 422


def test_excel_output(client, admin, cons_a, cons_b, company):
    add_people(client, admin, cons_a, cons_b, company)
    r = client.get(URL, headers=admin, params={"include_personal": "true"})  # xlsx is the default
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"] and r.headers["Content-Disposition"].endswith('.xlsx"')
    ws = load_workbook(io.BytesIO(r.content)).active
    head = [c.value for c in ws[1]]
    assert head[:3] == ["full_name", "employee_code", "email"] and head[-3:] == ["date_of_birth", "address", "salary"]
    first = [c.value for c in ws[2]]
    assert first[0] == "Asha Rao" and first[head.index("salary")] == 30000 and ws.max_row == 5
    assert ws.freeze_panes == "A2"


def test_formula_injection_is_defused_in_both_formats(client, admin, cons_a):
    client.post("/api/employees", headers=cons_a, json={"full_name": "=HYPERLINK(\"http://evil\")", "address": "@cmd"})
    csv_row = rows_csv(client.get(URL, headers=admin, params={"format": "csv", "include_personal": "true"}))[0]
    assert csv_row["full_name"].startswith("'=") and csv_row["address"].startswith("'@")
    ws = load_workbook(io.BytesIO(client.get(URL, headers=admin, params={"include_personal": "true"}).content)).active
    assert ws["A2"].value.startswith("'=") and ws["A2"].data_type == "s"


def test_exported_file_can_be_imported_again(client, admin, cons_a, cons_b, company):
    add_people(client, admin, cons_a, cons_b, company)
    raw = client.get(URL, headers=admin, params={"format": "csv", "include_personal": "true"}).content
    parsed = imp.parse_upload("export.csv", raw)
    assert {"full_name", "email", "joining_date", "company", "date_of_birth", "salary"} <= set(parsed.rows[0][1])
    assert len(parsed.rows) == 4


def test_row_limit_is_reported(client, admin, cons_a, monkeypatch):
    for n in range(3):
        client.post("/api/employees", headers=cons_a, json={"full_name": f"Person {n}"})
    monkeypatch.setattr(employee_export, "EXPORT_LIMIT", 2)
    r = client.get(URL, headers=admin, params={"format": "csv"})
    assert r.headers["X-Export-Rows"] == "2" and r.headers["X-Export-Truncated"] == "true" and len(rows_csv(r)) == 2
