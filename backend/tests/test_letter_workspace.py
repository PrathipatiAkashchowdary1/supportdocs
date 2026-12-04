"""Document workspace data: GET /api/letters/{id} (version chain, related documents, size) and view/download auditing."""
from io import BytesIO
from pathlib import Path

from docx import Document

from tests.test_documents import _setup_request


def _fake_pdf(monkeypatch, payload: bytes = b"%PDF-1.4\nhello workspace\n%%EOF\n"):
    from app.services import documents

    def fake_convert(_docx: Path, pdf: Path) -> None:
        pdf.write_bytes(payload)

    monkeypatch.setattr(documents, "convert_docx_to_pdf", fake_convert)


def _generated(client, admin, cons_a, company, template, monkeypatch):
    _fake_pdf(monkeypatch)
    _, _, req = _setup_request(client, cons_a, admin, company, template)
    client.post(f"/api/letter-requests/{req['id']}/approve", headers=admin)
    letter = client.post(f"/api/letter-requests/{req['id']}/generate", headers=admin).json()
    return req, letter


def test_detail_for_admin_and_owner(client, admin, cons_a, company, template, monkeypatch):
    req, letter = _generated(client, admin, cons_a, company, template, monkeypatch)
    url = f"/api/letters/{letter['id']}"
    a = client.get(url, headers=admin).json()
    assert a["request_number"] == req["request_number"] and a["request_status"] == "GENERATED" and a["term_number"] == 1
    assert (a["version_number"], a["version_count"]) == (1, 1) and a["generated_by"] == "admin"
    assert a["size_bytes"] == len(client.get(f"{url}/download", headers=admin).content)
    assert a["related"] == [] and [v["id"] for v in a["versions"]] == [letter["id"]] and a["versions"][0]["current"] is True
    assert "file_path" not in a and "pdf_data" not in a

    o = client.get(url, headers=cons_a).json()
    assert o["generated_by"] is None and o["versions"] == []  # admin-only detail stays admin-only
    assert o["letter_number"] == a["letter_number"] and o["size_bytes"] == a["size_bytes"]


def test_regeneration_builds_a_version_chain_that_non_admins_cannot_see(client, admin, cons_a, company, template, monkeypatch):
    _, v1 = _generated(client, admin, cons_a, company, template, monkeypatch)
    v2 = client.post(f"/api/letters/{v1['id']}/regenerate", headers=admin, json={}).json()

    d2 = client.get(f"/api/letters/{v2['id']}", headers=admin).json()
    assert (d2["version_number"], d2["version_count"]) == (2, 2)
    assert [(v["id"], v["current"]) for v in d2["versions"]] == [(v1["id"], False), (v2["id"], True)]
    d1 = client.get(f"/api/letters/{v1['id']}", headers=admin).json()
    assert d1["status"] == "SUPERSEDED" and (d1["version_number"], d1["version_count"]) == (1, 2)

    # the owner only ever sees the current version; the old one is gone for them
    assert client.get(f"/api/letters/{v1['id']}", headers=cons_a).status_code == 404
    o = client.get(f"/api/letters/{v2['id']}", headers=cons_a).json()
    assert o["version_number"] == 2 and o["versions"] == [] and o["related"] == []


def test_other_tenants_and_hidden_letters_are_not_found(client, admin, cons_a, cons_b, user_a, company, template, monkeypatch):
    _, letter = _generated(client, admin, cons_a, company, template, monkeypatch)
    url = f"/api/letters/{letter['id']}"
    for h in (cons_b, user_a):
        assert client.get(url, headers=h).status_code == 404
    assert client.get(url).status_code == 401
    client.post(f"{url}/revoke", headers=admin)  # withdrawn: hidden from the owner, still visible to admins
    assert client.get(url, headers=cons_a).status_code == 404
    assert client.get(url, headers=admin).json()["status"] == "REVOKED"


def test_other_documents_of_the_same_request_are_listed_not_versioned(client, admin, cons_a, company, monkeypatch):
    _fake_pdf(monkeypatch)
    doc = Document()
    doc.add_paragraph("{{employee_name}} {{month_year}}")
    buf = BytesIO()
    doc.save(buf)
    t = client.post("/api/templates", headers=admin, data={"name": "Payslip", "letter_type": "Payslip", "company_id": company["id"]},
                    files={"file": ("p.docx", buf.getvalue(), "application/octet-stream")}).json()
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "Pay Person"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Dev"}).json()["id"]
    rid = client.post("/api/letter-requests", headers=cons_a, json={"employee_id": eid, "employee_term_id": tid, "letter_type": "Payslip"}).json()["id"]
    client.post(f"/api/letter-requests/{rid}/approve", headers=admin)
    batch = client.post(f"/api/letter-requests/{rid}/generate-payslips", headers=admin, json={
        "company_id": company["id"], "template_id": t["id"], "letter_date": "2026-11-30", "start_month": "2026-09", "end_month": "2026-11",
    }).json()["letters"]
    assert len(batch) == 3
    first = batch[0]["id"]
    for h in (admin, cons_a):
        d = client.get(f"/api/letters/{first}", headers=h).json()
        assert d["version_count"] == 1  # the other months are separate documents, not versions
        assert sorted(r["id"] for r in d["related"]) == sorted(x["id"] for x in batch[1:])
    # revoking one month removes it from the owner's related list but not the admin's
    client.post(f"/api/letters/{batch[1]['id']}/revoke", headers=admin)
    assert len(client.get(f"/api/letters/{first}", headers=cons_a).json()["related"]) == 1
    assert len(client.get(f"/api/letters/{first}", headers=admin).json()["related"]) == 2


def test_previewing_and_downloading_are_audited_separately(client, admin, cons_a, company, template, monkeypatch):
    _, letter = _generated(client, admin, cons_a, company, template, monkeypatch)
    url = f"/api/letters/{letter['id']}/download"
    assert client.get(url, headers=cons_a, params={"inline": True}).status_code == 200
    assert client.get(url, headers=cons_a, params={"inline": True}).status_code == 200
    assert client.get(url, headers=cons_a).status_code == 200
    actions = [x["action"] for x in client.get("/api/audit-logs", params={"page_size": 100}, headers=admin).json()["items"]]
    assert actions.count("LETTER_VIEWED") == 2 and actions.count("LETTER_DOWNLOADED") == 1
