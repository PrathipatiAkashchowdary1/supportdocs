import tempfile
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from app.document_engine.context import canonical
from app.document_engine.replacer import find_placeholders, render_docx
from app.services import storage
from tests.conftest import docx_bytes


# ---------- engine unit tests ----------
def test_split_run_placeholders_replaced_everywhere(tmp_path):
    src = tmp_path / "t.docx"
    src.write_bytes(docx_bytes())
    assert set(find_placeholders(src)) >= {"NAME", "ROLE", "FROM_DATE", "to_date", "company_name", "letter_number", "DATE"}
    values = {"employee_name": "Akash", "designation": "Dev", "joining_date": "01-01-2025", "leaving_date": "31-12-2025",
              "company_name": "VividOne", "letter_number": "LTR-2026-000001", "letter_date": "05-10-2026"}
    out = tmp_path / "o.docx"
    unresolved = render_docx(src, out, lambda n: values.get(canonical(n)))
    assert unresolved == set()
    d = Document(str(out))
    text = "\n".join(p.text for p in d.paragraphs)
    assert "Dear Akash, you worked as Dev from 01-01-2025 to 31-12-2025." in text
    assert "LTR-2026-000001 dated 05-10-2026" in text
    assert d.tables[0].cell(0, 0).text == "Company: VividOne"
    assert d.sections[0].header.paragraphs[0].text == "VividOne HR"  # headers handled too
    assert "{{" not in text


def test_unresolved_placeholders_reported_not_silently_dropped(tmp_path):
    src = tmp_path / "t.docx"
    src.write_bytes(docx_bytes())
    out = tmp_path / "o.docx"
    unresolved = render_docx(src, out, lambda n: "x" if canonical(n) == "employee_name" else None)
    assert "ROLE" in {u.strip() for u in unresolved} or "ROLE" in unresolved or any("ROLE" in u for u in unresolved)
    assert "{{" in "\n".join(p.text for p in Document(str(out)).paragraphs)  # left visible, never blanked


def test_malformed_single_closing_brace_is_still_replaced(tmp_path):
    d = Document()
    d.add_paragraph("to {{TO_DATE}, done {{ NAME }}")
    src = tmp_path / "m.docx"
    d.save(str(src))
    out = tmp_path / "o.docx"
    render_docx(src, out, lambda n: {"to_date": "31-12-2025", "name": "Akash"}.get(n.lower()))
    assert Document(str(out)).paragraphs[0].text == "to 31-12-2025, done Akash"


def test_legacy_alias_mapping():
    assert canonical("NAME") == "employee_name" and canonical("join_DATE") == "joining_date"
    assert canonical("EMP_ID") == "employee_code" and canonical("DATE") == "letter_date"


def test_pdf_storage_uses_large_blob_on_mysql():
    from sqlalchemy.dialects import mysql
    from sqlalchemy.schema import CreateTable

    from app.models import Letter

    ddl = str(CreateTable(Letter.__table__).compile(dialect=mysql.dialect()))
    assert "pdf_data LONGBLOB" in ddl


def test_pdf_validation_rejects_truncated_data():
    from app.document_engine.pdf import PdfConversionError, validate_pdf_data

    validate_pdf_data(b"%PDF-1.7\ncontents\n%%EOF\n")
    with pytest.raises(PdfConversionError):
        validate_pdf_data(b"%PDF-1.7\n" + b"x" * 65527)


def test_revised_salary_overrides_term_salary_and_breakdown():
    from datetime import date
    from decimal import Decimal

    from app.document_engine.context import build_context
    from app.models import Company, Employee, EmployeeTerm

    employee = Employee(full_name="Akash", gender="Male")
    term = EmployeeTerm(term_number=1, salary=Decimal("600000"))
    company = Company(name="VividOne", code="VIVID")
    context = build_context(
        employee, term, company, date(2026, 10, 7), "LTR-2026-000001",
        {"revised_salary": "720000"},
    )

    assert context["salary"] == "720000.00"
    assert context["base_annum"] == "360000.00"
    assert context["hra_annum"] == "144000.00"
    assert context["other_annum"] == "216000.00"
    assert context["total_monthly"] == "60000.00"


def test_real_legacy_templates_all_resolve_to_known_fields():
    """Every placeholder in the 32 shipped templates maps to something the context builder can produce."""
    from datetime import date
    from decimal import Decimal

    from app.document_engine.context import ALLOWED_PARAMS, build_context
    from app.models import Company, Employee, EmployeeTerm
    emp = Employee(full_name="A", gender="Male")
    term = EmployeeTerm(term_number=1, salary=Decimal("600000"), joining_date=date(2024, 1, 1), leaving_date=date(2026, 1, 1),
                        designation="D", department="X", employee_code="E1")
    ctx = build_context(emp, term, Company(name="C", code="C"), date.today(), "N", {k: "1" for k in ALLOWED_PARAMS})
    ctx["gender"] = "Male"
    known = set(ctx)
    root = Path(__file__).resolve().parents[2] / "legacy_templates"
    unknown = set()
    for f in root.glob("*/*.docx"):
        for ph in find_placeholders(f):
            if canonical(ph) not in known:
                unknown.add((f.name, ph))
    assert unknown == set()


# ---------- upload validation / path safety ----------
def test_safe_path_blocks_traversal():
    from app.core.errors import AppError
    for bad in ("../../etc/passwd", "/etc/passwd", "templates/../../x"):
        with pytest.raises(AppError):
            storage.safe_path(bad)


def test_invalid_template_uploads(client, admin, company):
    def up(name, data):
        return client.post("/api/templates", headers=admin, files={"file": (name, data, "application/octet-stream")},
                           data={"name": "T", "letter_type": "Experience Letter", "company_id": company["id"]})
    assert up("x.txt", b"hello").status_code == 400
    assert up("x.docx", b"not a zip").status_code == 400
    assert up("x.docx", b"PK\x03\x04junkjunkjunk").status_code == 400
    assert up("x.docx", b"").status_code == 400
    assert up("../../evil.docx", docx_bytes()).status_code == 201  # client file name is never used on disk
    big = docx_bytes(extra="x") + b"0" * (6 * 1024 * 1024)
    assert up("big.docx", big).status_code in (400, 413)


def test_template_versioning_and_no_path_leak(client, admin, company, template):
    r = client.post("/api/templates", headers=admin, data={"name": "Experience Letter", "letter_type": "Experience Letter",
                    "company_id": company["id"]}, files={"file": ("v2.docx", docx_bytes(), "application/octet-stream")})
    assert r.json()["version"] == 2 and "file_path" not in r.json() and template["version"] == 1
    assert "company_name" in template["required_fields"]
    assert "letter_number" not in template["required_fields"]


# ---------- end-to-end workflow ----------
def _setup_request(client, h_owner, admin, company, template, with_dates=True):
    """Owner creates employee + term; Employee ID and Company ID are then assigned by the admin (they are locked for owners)."""
    eid = client.post("/api/employees", headers=h_owner, json={"full_name": "Akash Chowdary", "gender": "Male"}).json()["id"]
    term = {"designation": "Developer"}
    if with_dates:
        term |= {"joining_date": "2025-01-01", "leaving_date": "2025-12-31"}
    tid = client.post(f"/api/employees/{eid}/terms", headers=h_owner, json=term).json()["id"]
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin,
                     json={"company_id": company["id"], "employee_code": "E001"})
    assert r.status_code == 200, r.text
    r = client.post("/api/letter-requests", headers=h_owner,
                    json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter"})
    assert r.status_code == 201, r.text
    return eid, tid, r.json()


def test_full_workflow_consultancy(client, admin, cons_a, cons_b, user_a, company, template, monkeypatch):
    from app.document_engine import pdf
    from app.services import documents

    rendered_docx: list[bytes] = []
    rendered_docx_paths: list[Path] = []
    convert = pdf.convert_docx_to_pdf

    def capture_rendered_docx(docx_path: Path, pdf_path: Path) -> None:
        rendered_docx.append(docx_path.read_bytes())
        rendered_docx_paths.append(docx_path)
        convert(docx_path, pdf_path)

    monkeypatch.setattr(documents, "convert_docx_to_pdf", capture_rendered_docx)

    eid, tid, req = _setup_request(client, cons_a, admin, company, template, with_dates=False)
    assert req["request_number"].startswith("REQ-") and req["status"] == "PENDING_ADMIN"
    rid = req["id"]

    # pending request is NOT a letter
    assert client.get("/api/letters", headers=cons_a).json()["total"] == 0

    # validation reports missing fields; generation is refused
    assign = {"company_id": company["id"], "template_id": template["id"], "letter_date": "2026-10-05"}
    v = client.post(f"/api/letter-requests/{rid}/validate", json=assign, headers=admin).json()
    assert v == {"valid": False, "missing_fields": ["joining_date", "leaving_date"]}
    # not approved yet: generation is refused by the server regardless of the data
    na = client.post(f"/api/letter-requests/{rid}/generate", json=assign, headers=admin)
    assert na.status_code == 409 and na.json()["error"]["code"] == "NOT_APPROVED"
    assert client.post(f"/api/letter-requests/{rid}/approve", headers=cons_a).status_code == 403
    assert client.post(f"/api/letter-requests/{rid}/approve", headers=admin).status_code == 200
    g = client.post(f"/api/letter-requests/{rid}/generate", json=assign, headers=admin)
    assert g.status_code == 422 and g.json()["error"]["code"] == "MISSING_REQUIRED_FIELDS"
    assert g.json()["error"]["details"] == ["joining_date", "leaving_date"]

    # owner completes the data; consultancy still cannot generate
    client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a,
                 json={"joining_date": "2025-01-01", "leaving_date": "2025-12-31"})
    assert client.post(f"/api/letter-requests/{rid}/generate", json=assign, headers=cons_a).status_code == 403

    # other consultancy / users cannot even see the request
    assert client.get(f"/api/letter-requests/{rid}", headers=cons_b).status_code == 404
    assert client.get(f"/api/letter-requests/{rid}", headers=user_a).status_code == 404

    # admin validates + generates
    assert client.post(f"/api/letter-requests/{rid}/validate", json=assign, headers=admin).json()["valid"] is True
    g = client.post(f"/api/letter-requests/{rid}/generate", json=assign, headers=admin)
    assert g.status_code == 201, g.text
    letter = g.json()
    assert letter["letter_number"].startswith("LTR-2026-") and letter["letter_date"] == "2026-10-05"
    assert "file_path" not in letter
    assert client.get(f"/api/letter-requests/{rid}", headers=cons_a).json()["status"] == "GENERATED"

    # visible + downloadable by the owner only
    lid = letter["id"]
    assert client.get("/api/letters", headers=cons_a).json()["total"] == 1
    dl = client.get(f"/api/letters/{lid}/download", headers=cons_a)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF") and dl.headers["content-type"] == "application/pdf"
    assert b"%%EOF" in dl.content[-4096:]
    assert client.get(f"/api/letters/{lid}/download").status_code == 401
    for other in (cons_b, user_a):
        assert client.get(f"/api/letters/{lid}/download", headers=other).status_code == 404
        assert client.get(f"/api/letters/{lid}", headers=other).status_code == 404
    assert client.get(f"/api/letters/{lid}/download?format=docx", headers=cons_a).status_code == 422
    assert client.get(f"/api/letters/{lid}/download?format=docx", headers=admin).status_code == 422

    # Rendered DOCX exists only long enough for conversion; the permanent output is PDF only.
    from app.database.session import session_factory
    from app.models import Letter
    with session_factory()() as s:
        row = s.get(Letter, lid)
        pdf_data = row.pdf_data
        text = "\n".join(p.text for p in Document(BytesIO(rendered_docx[0])).paragraphs)
        row.pdf_data = b"%PDF-1.7\n" + b"x" * 65527
        s.commit()
    corrupt = client.get(f"/api/letters/{lid}/download", headers=cons_a)
    assert corrupt.status_code == 500
    assert corrupt.json()["error"]["code"] == "PDF_CORRUPT"
    with session_factory()() as s:
        s.get(Letter, lid).pdf_data = pdf_data
        s.commit()
    assert "Dear Akash Chowdary, you worked as Developer from 01-01-2025 to 31-12-2025." in text
    assert letter["letter_number"] in text and "05-10-2026" in text and "{{" not in text
    assert not rendered_docx_paths[0].exists()
    assert rendered_docx_paths[0].is_relative_to(Path(tempfile.gettempdir()).resolve())
    assert pdf_data.startswith(b"%PDF")
    assert b"%%EOF" in pdf_data[-4096:]
    assert row.file_path is None
    assert not list(storage.storage_root().glob("generated_letters/**/*.pdf"))
    assert not list(storage.storage_root().glob("generated_letters/**/*.docx"))

    # cannot generate twice from the same request
    assert client.post(f"/api/letter-requests/{rid}/generate", json=assign, headers=admin).status_code == 409

    # regeneration => NEW record, old kept as history, only the new one is visible to the owner
    rg = client.post(f"/api/letters/{lid}/regenerate", json={"letter_date": "2026-10-06"}, headers=admin)
    assert rg.status_code == 201
    new = rg.json()
    assert new["letter_number"] != letter["letter_number"] and new["supersedes_letter_id"] == lid
    assert new["letter_date"] == "2026-10-06"
    assert client.get(f"/api/letters/{lid}/download", headers=cons_a).status_code == 404  # superseded: hidden from portal
    assert [x["id"] for x in client.get("/api/letters", headers=cons_a).json()["items"]] == [new["id"]]
    admin_all = client.get("/api/letters", headers=admin).json()
    assert admin_all["total"] == 2
    old_admin = client.get(f"/api/letters/{lid}", headers=admin).json()
    assert old_admin["status"] == "SUPERSEDED" and old_admin["letter_date"] == "2026-10-05"  # history unchanged


def test_user_flow_and_assignment_rules(client, admin, user_a, company, template):
    _, _, req = _setup_request(client, user_a, admin, company, template)
    rid = req["id"]
    assert client.post("/api/letter-requests", headers=user_a, json={
        "employee_id": req["employee_id"],
        "employee_term_id": req["employee_term_id"],
        "letter_type": req["letter_type"],
        "params": {"revised_salary": "720000"},
    }).status_code == 403
    # user cannot assign / reject / validate
    assert client.put(f"/api/letter-requests/{rid}/assign", headers=user_a,
                      json={"company_id": company["id"], "template_id": template["id"]}).status_code == 403
    # template/company mismatch is rejected
    other = client.post("/api/companies", json={"name": "Other", "code": "OTH"}, headers=admin).json()
    bad = client.put(f"/api/letter-requests/{rid}/assign", headers=admin,
                     json={"company_id": other["id"], "template_id": template["id"]})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "TEMPLATE_COMPANY_MISMATCH"
    # inactive template cannot be used
    client.patch(f"/api/templates/{template['id']}", json={"is_active": False}, headers=admin)
    inactive = client.put(f"/api/letter-requests/{rid}/assign", headers=admin,
                          json={"company_id": company["id"], "template_id": template["id"]})
    assert inactive.status_code == 422
    client.patch(f"/api/templates/{template['id']}", json={"is_active": True}, headers=admin)
    # unknown letter type refused for requests
    eid = client.get("/api/employees", headers=user_a).json()["items"][0]["id"]
    tid = client.get(f"/api/employees/{eid}/terms", headers=user_a).json()[0]["id"]
    assert client.post("/api/letter-requests", headers=user_a,
                       json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Nonsense"}).status_code == 422
    # unsupported params are refused (cannot smuggle employee data via the request)
    assert client.post("/api/letter-requests", headers=user_a, json={
        "employee_id": eid, "employee_term_id": tid, "letter_type": "Experience Letter",
        "params": {"employee_name": "Forged"}}).status_code == 422
    # reject then cancel rules
    assert client.post(f"/api/letter-requests/{rid}/reject", json={"admin_notes": "Incomplete"}, headers=admin).status_code == 200
    assert client.post(f"/api/letter-requests/{rid}/cancel", headers=user_a).status_code == 409
    # letter types come from templates, not code
    assert client.get("/api/letter-types", headers=user_a).json() == ["Experience Letter"]


def test_hike_letter_requires_admin_revised_salary(client, admin, user_a, company):
    template_response = client.post(
        "/api/templates",
        headers=admin,
        data={"name": "Hike Letter", "letter_type": "Hike Letter", "company_id": company["id"]},
        files={"file": ("hike.docx", docx_bytes(extra="Revised salary: {{SALARY}}"), "application/octet-stream")},
    )
    assert template_response.status_code == 201, template_response.text
    template = template_response.json()

    employee = client.post(
        "/api/employees", headers=user_a, json={"full_name": "Hike Employee", "gender": "Male"}
    ).json()
    term_response = client.post(
        f"/api/employees/{employee['id']}/terms",
        headers=user_a,
        json={
            "joining_date": "2024-01-01",
            "leaving_date": "2026-01-01",
            "salary": "600000",
            "designation": "Developer",
        },
    )
    assert term_response.status_code == 201, term_response.text
    req_response = client.post(
        "/api/letter-requests",
        headers=user_a,
        json={
            "employee_id": employee["id"],
            "employee_term_id": term_response.json()["id"],
            "letter_type": "Hike Letter",
        },
    )
    assert req_response.status_code == 201, req_response.text

    payload = {
        "company_id": company["id"],
        "template_id": template["id"],
        "letter_date": "2026-10-07",
    }
    missing_salary = client.post(
        f"/api/letter-requests/{req_response.json()['id']}/validate", headers=admin, json=payload
    )
    assert missing_salary.status_code == 200
    assert missing_salary.json() == {"valid": False, "missing_fields": ["revised_salary"]}

    with_salary = client.post(
        f"/api/letter-requests/{req_response.json()['id']}/validate",
        headers=admin,
        json={**payload, "params": {"revised_salary": "720000"}},
    )
    assert with_salary.status_code == 200
    assert with_salary.json() == {"valid": True, "missing_fields": []}

    invalid_salary = client.post(
        f"/api/letter-requests/{req_response.json()['id']}/validate",
        headers=admin,
        json={**payload, "params": {"revised_salary": "not-a-number"}},
    )
    assert invalid_salary.status_code == 422


def test_unique_numbers_and_audit_trail(client, admin, cons_a, company, template):
    nums = []
    for _ in range(2):
        _, _, req = _setup_request(client, cons_a, admin, company, template)
        client.post(f"/api/letter-requests/{req['id']}/approve", headers=admin)
        g = client.post(f"/api/letter-requests/{req['id']}/generate", headers=admin,
                        json={"company_id": company["id"], "template_id": template["id"], "letter_date": "2026-10-05"})
        assert g.status_code == 201, g.text
        nums.append(g.json()["letter_number"])
    assert nums == ["LTR-2026-000001", "LTR-2026-000002"]
    actions = {a["action"] for a in client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]}
    assert {"LOGIN", "COMPANY_CREATED", "TEMPLATE_UPLOADED", "EMPLOYEE_CREATED", "LETTER_REQUESTED", "LETTER_GENERATED"} <= actions
    dump = str(client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json())
    assert "password" not in dump.lower().replace("password_changed", "") or "***" in dump
    d = client.get("/api/admin/dashboard", headers=admin).json()
    assert d["stats"]["generated_letters"] == 2 and d["stats"]["active_templates"] == 1
    assert client.get("/api/dashboard", headers=cons_a).json()["stats"]["available_letters"] == 2


def test_india_national_working_day_counts():
    from datetime import date

    from app.services.payslips import month_calendar_days, month_range, month_working_days

    assert month_working_days(2026, 1) == 21  # Republic Day is a weekday
    assert month_working_days(2026, 8) == 21  # Independence Day falls on a Saturday
    assert month_working_days(2026, 10) == 21  # Gandhi Jayanti is a weekday
    assert month_calendar_days(2026, 9) == 30
    assert month_calendar_days(2026, 10) == 31
    assert month_calendar_days(2026, 11) == 30
    assert len(month_range(date(2026, 1, 1), date(2026, 12, 1))) == 12
    assert month_range(date(2027, 1, 1), date(2026, 12, 1)) == []
    assert month_range(date(2020, 1, 1), date(2028, 5, 1)) == []


def test_admin_generates_payslips_for_month_range(client, admin, cons_a, company, monkeypatch):
    from app.services import documents

    template_doc = Document()
    template_doc.add_paragraph("{{employee_name}} {{month_year}} {{days_worked}} {{total_days}}")
    template_data = BytesIO()
    template_doc.save(template_data)
    template_response = client.post(
        "/api/templates",
        headers=admin,
        data={"name": "Payslip", "letter_type": "Payslip", "company_id": company["id"]},
        files={"file": ("payslip.docx", template_data.getvalue(), "application/octet-stream")},
    )
    assert template_response.status_code == 201, template_response.text
    template = template_response.json()

    employee = client.post(
        "/api/employees", headers=cons_a, json={"full_name": "Payslip Employee"}
    ).json()
    term_response = client.post(
        f"/api/employees/{employee['id']}/terms", headers=cons_a, json={"designation": "Developer"}
    )
    assert term_response.status_code == 201, term_response.text
    request_response = client.post(
        "/api/letter-requests",
        headers=cons_a,
        json={
            "employee_id": employee["id"],
            "employee_term_id": term_response.json()["id"],
            "letter_type": "Payslip",
        },
    )
    assert request_response.status_code == 201, request_response.text
    request_id = request_response.json()["id"]
    payload = {
        "company_id": company["id"],
        "template_id": template["id"],
        "letter_date": "2026-11-30",
        "start_month": "2026-09",
        "end_month": "2026-11",
    }
    path = f"/api/letter-requests/{request_id}/generate-payslips"
    assert client.post(path, headers=cons_a, json=payload).status_code == 403
    assert client.post(path, headers=admin, json=payload).status_code == 409  # not approved yet
    assert client.post(f"/api/letter-requests/{request_id}/approve", headers=admin).status_code == 200

    rendered: list[str] = []

    def fake_convert(docx_path: Path, pdf_path: Path) -> None:
        rendered.append(Document(str(docx_path)).paragraphs[0].text)
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(b"%PDF-test\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)
    response = client.post(path, headers=admin, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["total"] == 3
    assert len(result["letters"]) == 3
    assert rendered == [
        "Payslip Employee Sep-2026 22 30",
        "Payslip Employee Oct-2026 21 31",
        "Payslip Employee Nov-2026 21 30",
    ]

    requests = client.get(
        "/api/letter-requests",
        headers=admin,
        params={"employee_id": employee["id"], "page_size": 100},
    ).json()["items"]
    generated = [item for item in requests if item["status"] == "GENERATED"]
    assert len(generated) == 1
    assert generated[0]["params"]["month_year"] == "Nov-2026"

    from sqlalchemy import event

    from app.database.session import get_engine

    list_sql: list[str] = []
    engine = get_engine()
    def capture_sql(_conn, _cursor, statement, _params, _ctx, _many):
        list_sql.append(statement.lower())

    event.listen(engine, "before_cursor_execute", capture_sql)
    try:
        visible_letters = client.get(
            "/api/letters",
            headers=admin,
            params={"request_id": request_id, "page_size": 100},
        ).json()
    finally:
        event.remove(engine, "before_cursor_execute", capture_sql)
    assert visible_letters["total"] == 3
    assert {letter["id"] for letter in visible_letters["items"]} == {letter["id"] for letter in result["letters"]}
    assert all("pdf_data" not in statement for statement in list_sql if statement.lstrip().startswith("select"))


def test_admin_can_revoke_and_delete_letters(client, admin, cons_a, company, template, monkeypatch):
    from app.services import documents

    _, _, req = _setup_request(client, cons_a, admin, company, template)

    def fake_convert(_docx_path: Path, pdf_path: Path) -> None:
        pdf_path.write_bytes(b"%PDF-test\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)
    client.post(f"/api/letter-requests/{req['id']}/approve", headers=admin)
    generated = client.post(
        f"/api/letter-requests/{req['id']}/generate",
        headers=admin,
        json={"company_id": company["id"], "template_id": template["id"], "letter_date": "2026-10-08"},
    )
    assert generated.status_code == 201, generated.text
    letter_id = generated.json()["id"]
    revoke_path = f"/api/letters/{letter_id}/revoke"

    assert client.post(revoke_path, headers=cons_a).status_code == 403
    revoked = client.post(revoke_path, headers=admin)
    assert revoked.status_code == 200 and revoked.json()["status"] == "REVOKED"
    assert client.get(f"/api/letters/{letter_id}", headers=cons_a).status_code == 404
    assert client.get(f"/api/letters/{letter_id}/download", headers=cons_a).status_code == 404
    admin_letters = client.get("/api/letters", headers=admin, params={"status": "REVOKED"}).json()
    assert admin_letters["total"] == 1 and admin_letters["items"][0]["id"] == letter_id
    assert client.post(revoke_path, headers=admin).status_code == 409

    assert client.delete(f"/api/letters/{letter_id}", headers=cons_a).status_code == 403
    deleted = client.delete(f"/api/letters/{letter_id}", headers=admin)
    assert deleted.status_code == 204
    assert client.get(f"/api/letters/{letter_id}", headers=admin).status_code == 404
    actions = {
        entry["action"]
        for entry in client.get("/api/audit-logs", headers=admin, params={"page_size": 100}).json()["items"]
    }
    assert {"LETTER_REVOKED", "LETTER_DELETED"} <= actions


def test_choosing_a_company_fills_an_empty_employee_term(client, admin, user_a, company, template, db):
    """The company picked while generating is saved on the employee's term when the term had none."""
    from app.models import EmployeeTerm

    _, _, req = _setup_request(client, user_a, admin, company, template)
    term = db.get(EmployeeTerm, req["employee_term_id"])
    term.company_id = None
    db.commit()
    r = client.put(f"/api/letter-requests/{req['id']}/assign", headers=admin, json={"company_id": company["id"], "template_id": template["id"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(EmployeeTerm, req["employee_term_id"]).company_id == company["id"]
