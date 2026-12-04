"""Bulk employee import from CSV / Excel."""
import io
from datetime import date
from types import SimpleNamespace

from openpyxl import Workbook

from app.models import AuditLog, Employee, EmployeeTerm, Notification
from app.services import employee_import as imp

BASE = "/api/employees/import"
HEADER = "full_name,email,phone,gender,date_of_birth,designation,joining_date,leaving_date,salary"


def csv_file(*lines, header=HEADER, name="people.csv", encoding="utf-8"):
    text = "\n".join([header, *lines]) + "\n"
    return {"file": (name, text.encode(encoding), "text/csv")}


def xlsx_file(rows, name="people.xlsx"):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return {"file": (name, buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}


def preview(client, h, files, **data):
    r = client.post(f"{BASE}/preview", headers=h, files=files, data=data)
    assert r.status_code == 200, r.text
    return r.json()


def do_import(client, h, files, **data):
    return client.post(BASE, headers=h, files=files, data=data)


def statuses(p):
    return {r["row"]: r["status"] for r in p["rows"]}


MIXED = (
    "Asha Rao,asha@example.org,9876543210,female,14-03-1995,Engineer,01-06-2022,,45000",       # 2 ok
    ",nobody@example.org,,,,,,,",                                                              # 3 no name
    "Bad Mail,not-an-email,,,,,,,",                                                            # 4
    "Bad Date,,,,31-02-2020,,,,",                                                              # 5
    "Bad Gender,,,robot,,,,,",                                                                 # 6
    "Backwards,,,,,,01-06-2022,01-01-2020,",                                                   # 7
    "Asha Again,ASHA@example.org,,,,,,,",                                                      # 8 repeats row 2's email
    "Ravi Kumar,,9123456780,m,1992-11-02,Accountant,15/01/2021,30 Apr 2024,\"38,000\"",        # 9 ok (other date styles)
)


# ------------------------------------------------------------------ access
def test_access_rules(client, admin, cons_a, user_a):
    assert client.post(f"{BASE}/preview", files=csv_file("A,,,,,,,,")).status_code == 401
    assert client.get(f"{BASE}/template").status_code == 401
    assert client.get(f"{BASE}/template", headers=user_a).status_code == 403
    assert client.post(f"{BASE}/preview", headers=user_a, files=csv_file("A,,,,,,,,")).status_code == 403
    assert do_import(client, user_a, csv_file("A,,,,,,,,")).status_code == 403


# ------------------------------------------------------------------ preview
def test_preview_judges_every_row_and_saves_nothing(client, admin, cons_a, db):
    p = preview(client, cons_a, csv_file(*MIXED))
    assert statuses(p) == {2: "ok", 3: "error", 4: "error", 5: "error", 6: "error", 7: "error", 8: "duplicate", 9: "ok"}
    assert p["counts"] == {"total": 8, "ok": 2, "warning": 0, "duplicate": 1, "error": 5, "importable": 2}
    by = {r["row"]: r for r in p["rows"]}
    assert "full_name is required" in by[3]["messages"][0]
    assert "not a valid email" in by[4]["messages"][0] and "not a date" in by[5]["messages"][0]
    assert "Use Male, Female or Other" in by[6]["messages"][0] and "before joining_date" in by[7]["messages"][0]
    assert "email" in by[8]["messages"][0] and by[8]["messages"][0].endswith("Skipped.")
    # what the importer understood, shown back in a consistent form
    assert by[2]["values"]["gender"] == "Female" and by[2]["values"]["date_of_birth"] == "1995-03-14" and by[2]["values"]["salary"] == "45000.00"
    assert by[9]["values"]["joining_date"] == "2021-01-15" and by[9]["values"]["leaving_date"] == "2024-04-30" and by[9]["values"]["salary"] == "38000.00"
    assert db.query(Employee).count() == 0


def test_existing_employees_are_detected_as_repeats(client, admin, cons_a, cons_b, db):
    client.post("/api/employees", headers=cons_a, json={"full_name": "Existing One", "email": "one@example.org"})
    p = preview(client, cons_a, csv_file("New Name,ONE@example.org,,,,,,,", "Other,other@example.org,,,,,,,"))
    assert statuses(p) == {2: "duplicate", 3: "ok"}
    # another consultancy's list is separate: the same email is fine there
    assert statuses(preview(client, cons_b, csv_file("New Name,one@example.org,,,,,,,"))) == {2: "ok"}
    # ... and the check can be switched off
    p = preview(client, cons_a, csv_file("New Name,one@example.org,,,,,,,"), duplicates="import")
    assert statuses(p) == {2: "warning"} and "Imported anyway" in p["rows"][0]["messages"][0]


def test_same_name_and_phone_or_birthdate_is_a_repeat(client, cons_a):
    p = preview(client, cons_a, csv_file("Sam Lee,,555,,1990-01-01,,,,", "sam lee,,555,,,,,,", "SAM LEE,,,,1990-01-01,,,,", "Sam Lee,,556,,1991-01-01,,,,"))
    assert statuses(p) == {2: "ok", 3: "duplicate", 4: "duplicate", 5: "ok"}


# ------------------------------------------------------------------ importing
def test_import_saves_only_good_rows_with_terms_and_records_it(client, admin, cons_a, cons_b, db):
    r = do_import(client, cons_a, csv_file(*MIXED))
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["created"], d["skipped"]) == (2, 6)
    assert {s["row"] for s in d["skipped_rows"]} == {3, 4, 5, 6, 7, 8}

    mine = client.get("/api/employees", headers=cons_a, params={"page_size": 100}).json()
    assert sorted(e["full_name"] for e in mine["items"]) == ["Asha Rao", "Ravi Kumar"]
    assert client.get("/api/employees", headers=cons_b).json()["total"] == 0  # not visible to another consultancy

    asha = db.query(Employee).filter_by(full_name="Asha Rao").one()
    assert asha.owner_type.value == "CONSULTANCY" and asha.gender == "Female" and asha.date_of_birth == date(1995, 3, 14)
    term = db.query(EmployeeTerm).filter_by(employee_id=asha.id).one()
    assert term.term_number == 1 and term.joining_date == date(2022, 6, 1) and str(term.salary) == "45000.00" and term.designation == "Engineer"

    actions = [a.action for a in db.query(AuditLog).order_by(AuditLog.id)]
    assert actions.count("EMPLOYEE_CREATED") == 2 and actions.count("EMPLOYEES_IMPORTED") == 1
    batch = db.query(AuditLog).filter_by(action="EMPLOYEES_IMPORTED").one()
    assert batch.new_values["created"] == 2 and batch.new_values["skipped"] == 6 and batch.new_values["file"] == "people.csv"
    # admins hear about it once, not once per employee
    notes = [n.message for n in db.query(Notification).filter(Notification.title == "Employees imported")]
    assert len(notes) == 1 and "imported 2 employees" in notes[0]


def test_row_without_job_details_gets_no_term(client, cons_a, db):
    assert do_import(client, cons_a, csv_file("Just Name,,,,,,,,")).json()["created"] == 1
    emp = db.query(Employee).filter_by(full_name="Just Name").one()
    assert db.query(EmployeeTerm).filter_by(employee_id=emp.id).count() == 0


def test_importing_the_same_file_twice_adds_nothing(client, cons_a):
    files = lambda: csv_file("Asha Rao,asha@example.org,,,,,,,")  # noqa: E731
    assert do_import(client, cons_a, files()).json()["created"] == 1
    again = do_import(client, cons_a, files())
    assert again.status_code == 422 and again.json()["error"]["code"] == "NOTHING_TO_IMPORT"
    assert client.get("/api/employees", headers=cons_a).json()["total"] == 1


def test_nothing_importable_is_refused(client, cons_a):
    r = do_import(client, cons_a, csv_file(",x@example.org,,,,,,,"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "NOTHING_TO_IMPORT"


# ------------------------------------------------------------------ administrator vs consultancy
def test_admin_must_choose_a_consultancy_and_may_set_id_and_company(client, admin, cons_a, company, db):
    from app.models import Consultancy, User

    cid = db.query(Consultancy).join(User, Consultancy.user_id == User.id).filter(User.username == "cons_a").one().id
    header = "full_name,employee_code,company,joining_date"
    row = f"Admin Added,EMP-9,{company['name']},01-01-2023"
    assert client.post(f"{BASE}/preview", headers=admin, files=csv_file(row, header=header)).json()["error"]["code"] == "OWNER_REQUIRED"
    assert client.post(f"{BASE}/preview", headers=admin, files=csv_file(row, header=header), data={"consultancy_id": 99999}).status_code == 422

    p = preview(client, admin, csv_file(row, "Bad Co,EMP-10,Nonexistent Ltd,01-01-2023", header=header), consultancy_id=cid)
    assert statuses(p) == {2: "ok", 3: "error"} and "not an active company" in p["rows"][1]["messages"][0]

    assert do_import(client, admin, csv_file(row, header=header), consultancy_id=cid).json()["created"] == 1
    emp = db.query(Employee).filter_by(full_name="Admin Added").one()
    assert emp.employee_code == "EMP-9" and emp.consultancy_id == cid
    term = db.query(EmployeeTerm).filter_by(employee_id=emp.id).one()
    assert term.company_id == company["id"] and term.employee_code == "EMP-9"
    # the consultancy is told, because someone else added to its list
    assert db.query(Notification).filter(Notification.title == "Employees imported").count() == 1
    assert client.get("/api/employees", headers=cons_a).json()["total"] == 1  # cons_a is the first consultancy

    # company can be given by its code too
    p = preview(client, admin, csv_file("By Code,E2,VIVID,", header="full_name,employee_code,company,joining_date"), consultancy_id=cid)
    assert statuses(p) == {2: "ok"}


def test_consultancy_cannot_set_id_or_company(client, cons_a, company, db):
    header = "full_name,employee_code,company"
    p = preview(client, cons_a, csv_file(f"Sneaky,EMP-1,{company['name']}", header=header))
    assert statuses(p) == {2: "warning"}
    assert [m.split(" was")[0] for m in p["rows"][0]["messages"]] == ["Employee ID", "Company"]
    assert do_import(client, cons_a, csv_file(f"Sneaky,EMP-1,{company['name']}", header=header)).json()["created"] == 1
    emp = db.query(Employee).filter_by(full_name="Sneaky").one()
    assert emp.employee_code is None and db.query(EmployeeTerm).filter_by(employee_id=emp.id).count() == 0
    # even if a consultancy names someone else's list, it still imports into its own
    other = do_import(client, cons_a, csv_file("Mine Anyway,,,,,,,,"), consultancy_id=99999)
    assert other.status_code == 200


# ------------------------------------------------------------------ reading files
def test_csv_variants_and_header_names(client, cons_a):
    semicolons = "Employee Name;Mobile No;DOB;Date of Joining;Notes\nJosé Martínez;12345;05-02-1990;07/08/2020;ignore me\n"
    f = {"file": ("x.csv", semicolons.encode("cp1252"), "text/csv")}  # Excel on Windows, semicolon style, accents
    p = preview(client, cons_a, f)
    assert statuses(p) == {2: "ok"} and p["rows"][0]["values"]["full_name"] == "José Martínez"
    assert p["rows"][0]["values"]["phone"] == "12345" and p["rows"][0]["values"]["joining_date"] == "2020-08-07"
    assert p["columns"]["ignored"] == ["Notes"] and "Employee Name" in p["columns"]["recognised"]
    bom = {"file": ("y.csv", "﻿Name,Email\nBom Person,bom@example.org\n\n,\n".encode(), "text/csv")}  # BOM, blank lines
    assert statuses(preview(client, cons_a, bom)) == {2: "ok"}


def test_excel_files_keep_dates_and_phone_numbers(client, cons_a, db):
    rows = [["Name", "Phone", "Employee ID", "Date of Birth", "Joining Date", "Salary"],
            ["Excel Person", 9876543210, 1042, date(1991, 7, 9), date(2023, 1, 2), 52000.5]]
    assert do_import(client, cons_a, xlsx_file(rows)).json()["created"] == 1
    e = db.query(Employee).filter_by(full_name="Excel Person").one()
    assert e.phone == "9876543210" and e.date_of_birth == date(1991, 7, 9)
    t = db.query(EmployeeTerm).filter_by(employee_id=e.id).one()
    assert t.joining_date == date(2023, 1, 2) and str(t.salary) == "52000.50"


def test_templates_download_and_import_cleanly(client, admin, cons_a):
    for fmt, kind in (("csv", "text/csv"), ("xlsx", "spreadsheetml")):
        r = client.get(f"{BASE}/template", headers=cons_a, params={"format": fmt})
        assert r.status_code == 200 and kind in r.headers["content-type"]
        name = f"template.{fmt}"
        p = preview(client, cons_a, {"file": (name, r.content, "x/y")})
        assert p["counts"]["importable"] == 2 and p["counts"]["error"] == 0, p
        assert "company" not in p["columns"]["recognised"] and "employee_code" not in p["columns"]["recognised"]
    admin_csv = client.get(f"{BASE}/template", headers=admin, params={"format": "csv"}).content.decode("utf-8-sig")
    assert "employee_code" in admin_csv.splitlines()[0] and "company" in admin_csv.splitlines()[0]


def test_bad_files_are_explained(client, cons_a, monkeypatch):
    def err(files):
        r = client.post(f"{BASE}/preview", headers=cons_a, files=files)
        assert r.status_code in (413, 422), r.text
        return r.json()["error"]

    assert err({"file": ("a.xls", b"x", "x/y")})["code"] == "INVALID_FILE"
    assert err({"file": ("a.csv", b"", "x/y")})["code"] == "INVALID_FILE"
    assert err({"file": ("a.csv", b"\n\n", "x/y")})["code"] == "INVALID_FILE"
    assert err({"file": ("a.csv", b"Email,Phone\nx@example.org,1\n", "x/y")})["code"] == "MISSING_COLUMN"
    assert err({"file": ("a.csv", b"Name\n", "x/y")})["code"] == "INVALID_FILE"
    assert err({"file": ("a.xlsx", b"this is not a zip file", "x/y")})["code"] == "INVALID_FILE"
    monkeypatch.setattr(imp, "MAX_ROWS", 3)
    assert err(csv_file(*["N,,,,,,,,"] * 4))["code"] == "TOO_MANY_ROWS"
    monkeypatch.setattr("app.routers.employee_import.get_settings", lambda: SimpleNamespace(max_upload_size=10))
    assert err(csv_file("A,,,,,,,,"))["code"] == "FILE_TOO_LARGE"


def test_long_values_status_and_amounts(client, cons_a):
    p = preview(client, cons_a, csv_file(f"{'x' * 201},,,,,,,,", "Ok Person,,,,,,,,"))
    assert statuses(p) == {2: "error", 3: "ok"} and "longer than 200" in p["rows"][0]["messages"][0]
    assert p["rows"][1]["values"]["employment_status"] == "ACTIVE"  # blank means active

    head = "full_name,employment_status,salary"
    p = preview(client, cons_a, csv_file('A,resigned,"Rs. 1,20,000.50"', "B,on notice period,-5", "C,,abc", header=head))
    by = {r["row"]: r for r in p["rows"]}
    assert by[2]["status"] == "ok" and by[2]["values"]["employment_status"] == "RESIGNED" and by[2]["values"]["salary"] == "120000.50"
    assert by[3]["status"] == "error" and "not a valid amount" in by[3]["messages"][0]
    assert by[4]["status"] == "error"
