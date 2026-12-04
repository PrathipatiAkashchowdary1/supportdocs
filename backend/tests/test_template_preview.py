"""Template workspace: placeholder inspection and PDF preview."""
from io import BytesIO
from pathlib import Path

from tests.conftest import docx_bytes
from tests.test_documents import _setup_request

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _fake_pdf(monkeypatch, seen: list[str] | None = None):
    from docx import Document

    from app.services import documents

    def fake_convert(docx: Path, pdf: Path) -> None:
        if seen is not None:
            doc = Document(str(docx))
            seen.append("\n".join(p.text for p in doc.paragraphs))
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)


def test_detail_lists_placeholders_and_flags_custom_fields(client, admin, company):
    r = client.post("/api/templates", headers=admin, data={"name": "Custom", "letter_type": "Experience Letter", "company_id": company["id"]},
                    files={"file": ("c.docx", docx_bytes(extra="{{project_code}}"), DOCX)})
    tid = r.json()["id"]
    d = client.get(f"/api/templates/{tid}", headers=admin).json()
    by_field = {p["field"]: p for p in d["placeholders"]}
    assert by_field["employee_name"]["standard"] is True and by_field["employee_name"]["name"] == "NAME"
    assert by_field["project_code"]["standard"] is False
    assert "file_path" not in d
    assert client.get("/api/templates/9999", headers=admin).status_code == 404


def test_preview_with_sample_data_stores_nothing(client, admin, template, monkeypatch):
    seen: list[str] = []
    _fake_pdf(monkeypatch, seen)
    r = client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF-") and r.headers["x-preview-unresolved"] == ""
    assert "Priya Sharma" in seen[0] and "PREVIEW" in seen[0]
    # no letter, no consumed number
    assert client.get("/api/letters", headers=admin).json()["total"] == 0


def test_preview_marks_unresolved_fields(client, admin, company, monkeypatch):
    seen: list[str] = []
    _fake_pdf(monkeypatch, seen)
    r = client.post("/api/templates", headers=admin, data={"name": "Custom", "letter_type": "Experience Letter", "company_id": company["id"]},
                    files={"file": ("c.docx", docx_bytes(extra="{{project_code}}"), DOCX)})
    p = client.post(f"/api/templates/{r.json()['id']}/preview", headers=admin, json={})
    assert p.headers["x-preview-unresolved"] == "project_code"
    assert "[project_code]" in seen[0]


def test_preview_with_real_employee_term_is_audited(client, admin, cons_a, company, template, monkeypatch):
    seen: list[str] = []
    _fake_pdf(monkeypatch, seen)
    eid, tid, _ = _setup_request(client, cons_a, admin, company, template)
    r = client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={"employee_term_id": tid})
    assert r.status_code == 200 and "Akash Chowdary" in seen[0]
    actions = {a["action"] for a in client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]}
    assert "TEMPLATE_PREVIEWED_WITH_EMPLOYEE" in actions
    assert client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={"employee_term_id": 99999}).status_code == 404


def test_preview_is_admin_only(client, cons_a, user_a, template):
    for h in (cons_a, user_a):
        assert client.post(f"/api/templates/{template['id']}/preview", headers=h, json={}).status_code == 403
        assert client.get(f"/api/templates/{template['id']}", headers=h).status_code == 403


def test_real_libreoffice_preview_if_available(client, admin, template):
    from app.document_engine.pdf import PdfConversionError, _find_soffice

    try:
        _find_soffice()
    except PdfConversionError:
        return  # LibreOffice not installed on this machine
    r = client.post(f"/api/templates/{template['id']}/preview", headers=admin, json={})
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    assert BytesIO(r.content).getbuffer().nbytes > 1000
