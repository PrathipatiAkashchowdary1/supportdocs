"""Five-step registration: employee -> compare plans -> term with plan -> UPI QR -> UTR, then admin verification and
per-term plan limits."""
import pytest

from app.services import plans, qr
from tests.conftest import docx_bytes

pytestmark = pytest.mark.plans

UPI = {"payments.upi_id": "supportdocs@okaxis", "payments.payee_name": "Support Docs"}


def _template(client, admin, company, letter_type):
    r = client.post("/api/templates", headers=admin, data={"name": letter_type, "letter_type": letter_type, "company_id": company["id"]},
                    files={"file": ("t.docx", docx_bytes(), "application/octet-stream")})
    assert r.status_code == 201, r.text


def _register(client, owner, plan="PLAN_2"):
    eid = client.post("/api/employees", headers=owner, json={"full_name": "Ravi Kumar"}).json()["id"]
    r = client.post(f"/api/employees/{eid}/terms", headers=owner,
                    json={"designation": "Intern", "joining_date": "2025-01-01", "plan_code": plan})
    assert r.status_code == 201, r.text
    return eid, r.json()["id"]


def _pay(client, who, eid, tid, utr, **extra):
    return client.post(f"/api/employees/{eid}/terms/{tid}/payments", headers=who, json={"utr_number": utr, **extra})


def _request(client, owner, eid, tid, letter_type):
    return client.post("/api/letter-requests", headers=owner,
                       json={"employee_id": eid, "employee_term_id": tid, "letter_type": letter_type})


def test_plan_catalog_matches_sheet(client, cons_a):
    data = client.get("/api/plans", headers=cons_a).json()
    assert [p["amount"] for p in data["plans"]] == ["1000", "2000", "3000", "3000", "7000", "15000", "30000"]
    by = {p["code"]: p for p in data["plans"]}
    assert by["PLAN_1"]["letter_types"] == ["Experience Letter", "Internship Certificate"]
    assert "Payslip" in by["PLAN_3"]["letter_types"] and "Appointment Letter" not in by["PLAN_3"]["letter_types"]
    assert "ESI & PF" in by["PLAN_7"]["letter_types"] and "ESI & PF" not in by["PLAN_6"]["letter_types"]
    assert data["upi_configured"] is False


def test_full_registration_and_verification(client, admin, cons_a, company):
    _template(client, admin, company, "Experience Letter")
    _template(client, admin, company, "Payslip")
    assert client.put("/api/settings", headers=admin, json={"values": UPI}).status_code == 200

    eid, tid = _register(client, cons_a)
    emp = client.get(f"/api/employees/{eid}", headers=cons_a).json()
    term = emp["terms"][0]
    assert term["plan_code"] == "PLAN_2" and term["payment_status"] == "UNPAID" and term["allowed_letter_types"] == []
    assert emp["payment_status"] == "UNPAID"

    r = _request(client, cons_a, eid, tid, "Experience Letter")
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYMENT_REQUIRED"

    # the QR carries the amount of the term's plan
    q = client.get(f"/api/employees/{eid}/terms/{tid}/payment-qr", headers=cons_a).json()
    assert q["amount"] == "2000.00" and "pa=supportdocs@okaxis" in q["upi_uri"] and "am=2000.00" in q["upi_uri"]
    assert [i["term_number"] for i in q["items"]] == [1] and q["note"] == f"REG{eid}T1"
    assert len(q["qr"]) == len(q["qr"][0]) and len(q["qr"]) >= 21

    assert _pay(client, cons_a, eid, tid, "12ab").status_code == 422
    r = _pay(client, cons_a, eid, tid, "4123 4567 8901")
    assert r.status_code == 201, r.text
    pay = r.json()["payment"]
    # paying sends the plan's documents (those with a template) to the admin straight away:
    # Plan 2 has Experience Letter but not Payslip
    assert r.json()["requests_created"] == 1
    reqs = client.get(f"/api/letter-requests?employee_id={eid}", headers=admin).json()["items"]
    assert [(q["letter_type"], q["status"]) for q in reqs] == [("Experience Letter", "PENDING_ADMIN")]
    # the admin's "Payment to verify" notice says the documents came with the payment
    assert any(n["title"] == "Payment to verify" and "1 document request came" in n["message"]
               for n in client.get("/api/notifications", headers=admin).json()["items"])
    assert client.get(f"/api/letter-requests?employee_id={eid}", headers=cons_a).json()["total"] == 1  # visible to the payer
    assert pay["utr_number"] == "412345678901" and pay["status"] == "PENDING" and pay["term_numbers"] == [1]
    assert r.json()["employee"]["terms"][0]["payment_status"] == "PENDING"

    assert _pay(client, cons_a, eid, tid, "999999999999").status_code == 409
    # the plan is locked while its payment waits
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a, json={"plan_code": "PLAN_7"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "PLAN_LOCKED"
    r = _request(client, cons_a, eid, tid, "Experience Letter")
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYMENT_PENDING"

    # admin sees it waiting and is notified
    waiting = client.get("/api/payments?status=PENDING", headers=admin).json()
    assert waiting["total"] == 1 and waiting["items"][0]["plan_label"] == "Term 1 · Plan 2 · Internship"
    assert any(n["title"] == "Payment to verify" for n in client.get("/api/notifications", headers=admin).json()["items"])
    # a consultancy sees its own payments (payment history), not other tenants'
    mine = client.get("/api/payments", headers=cons_a).json()
    assert mine["total"] == 1 and mine["items"][0]["utr_number"] == "412345678901"

    r = client.post(f"/api/payments/{pay['id']}/approve", headers=admin, json={})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    assert r.json()["requests_created"] == 0  # already requested when the UTR was submitted
    assert client.post(f"/api/payments/{pay['id']}/reject", headers=admin, json={"note": "x"}).status_code == 409

    emp = client.get(f"/api/employees/{eid}", headers=cons_a).json()
    assert emp["terms"][0]["payment_status"] == "APPROVED" and emp["plan_code"] == "PLAN_2"
    assert _request(client, cons_a, eid, tid, "Experience Letter").status_code == 201
    r = _request(client, cons_a, eid, tid, "Payslip")  # Plan 2 (Internship) does not include payslips
    assert r.status_code == 403 and r.json()["error"]["code"] == "NOT_IN_PLAN"

    # term 2 has its own plan and payment; term 1's approval does not carry over
    t2 = client.post(f"/api/employees/{eid}/terms", headers=cons_a,
                     json={"designation": "Developer", "joining_date": "2025-07-01", "plan_code": "PLAN_3"}).json()
    assert t2["payment_status"] == "UNPAID"
    r = _request(client, cons_a, eid, t2["id"], "Payslip")
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYMENT_REQUIRED"
    assert client.get(f"/api/employees/{eid}/terms/{t2['id']}/payment-qr", headers=cons_a).json()["amount"] == "3000.00"
    r = _pay(client, cons_a, eid, t2["id"], "555566667777")
    p2 = r.json()["payment"]
    assert r.json()["requests_created"] == 2  # Plan 3 covers Experience Letter and Payslip
    client.post(f"/api/payments/{p2['id']}/approve", headers=admin, json={})
    assert _request(client, cons_a, eid, t2["id"], "Payslip").status_code == 201
    assert _request(client, cons_a, eid, tid, "Payslip").status_code == 403  # still not in term 1's plan


def test_several_terms_one_payment(client, admin, cons_a):
    """Add several terms each with a plan, then pay their total with one UTR; the admin's decision covers all of them."""
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid, t1 = _register(client, cons_a, "PLAN_2")
    client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Dev", "plan_code": "PLAN_5"})
    t3 = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Lead"}).json()["id"]  # no plan yet

    r = client.get(f"/api/employees/{eid}/payment-qr", headers=cons_a)
    assert r.status_code == 422 and r.json()["error"]["code"] == "PLAN_REQUIRED"  # every unpaid term needs a plan
    client.patch(f"/api/employees/{eid}/terms/{t3}", headers=cons_a, json={"plan_code": "PLAN_1"})

    q = client.get(f"/api/employees/{eid}/payment-qr", headers=cons_a).json()
    assert q["amount"] == "10000.00" and "am=10000.00" in q["upi_uri"] and q["note"] == f"REG{eid}T1-2-3"
    assert [(i["term_number"], i["amount"]) for i in q["items"]] == [(1, "2000.00"), (2, "7000.00"), (3, "1000.00")]
    sub = client.get(f"/api/employees/{eid}/payment-qr?terms={t1}&terms={t3}", headers=cons_a).json()
    assert sub["amount"] == "3000.00"

    r = client.post(f"/api/employees/{eid}/payments", headers=cons_a, json={"utr_number": "700070007000"})
    assert r.status_code == 201, r.text
    pay = r.json()["payment"]
    assert pay["amount"] == "10000.00" and pay["term_numbers"] == [1, 2, 3]
    assert {t["payment_status"] for t in r.json()["employee"]["terms"]} == {"PENDING"}
    r = client.post(f"/api/employees/{eid}/payments", headers=cons_a, json={"utr_number": "700070007001"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "NOTHING_TO_PAY"

    client.post(f"/api/payments/{pay['id']}/reject", headers=admin, json={"note": "Short by 1000"})
    assert {t["payment_status"] for t in client.get(f"/api/employees/{eid}", headers=cons_a).json()["terms"]} == {"REJECTED"}
    pay = client.post(f"/api/employees/{eid}/payments", headers=cons_a, json={"utr_number": "700070007002"}).json()["payment"]
    assert client.post(f"/api/payments/{pay['id']}/approve", headers=admin, json={}).status_code == 200
    assert client.get(f"/api/letter-requests?employee_id={eid}", headers=admin).json()["total"] == 0  # no templates here
    terms = client.get(f"/api/employees/{eid}", headers=cons_a).json()["terms"]
    assert [(t["plan_code"], t["payment_status"]) for t in terms] == [("PLAN_2", "APPROVED"), ("PLAN_5", "APPROVED"), ("PLAN_1", "APPROVED")]
    # a fourth term is paid on its own
    t4 = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "x", "plan_code": "PLAN_3"}).json()["id"]
    q = client.get(f"/api/employees/{eid}/payment-qr", headers=cons_a).json()
    assert q["amount"] == "3000.00" and [i["employee_term_id"] for i in q["items"]] == [t4]


def test_rejected_payment_cancels_its_requests(client, admin, cons_a, company):
    _template(client, admin, company, "Experience Letter")
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid, tid = _register(client, cons_a, "PLAN_1")
    r = _pay(client, cons_a, eid, tid, "121212121212")
    assert r.json()["requests_created"] == 1
    r = client.post(f"/api/payments/{r.json()['payment']['id']}/reject", headers=admin, json={"note": "Not received"})
    assert r.json()["requests_cancelled"] == 1
    reqs = client.get(f"/api/letter-requests?employee_id={eid}", headers=admin).json()["items"]
    assert [q["status"] for q in reqs] == ["CANCELLED"]
    # paying again raises them again
    assert _pay(client, cons_a, eid, tid, "121212121213").json()["requests_created"] == 1


def test_admin_edits_paid_term_and_plan(client, admin, cons_a, company):
    _template(client, admin, company, "Experience Letter")
    _template(client, admin, company, "Payslip")
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid, tid = _register(client, cons_a, "PLAN_2")
    pid = _pay(client, cons_a, eid, tid, "343434343434").json()["payment"]["id"]
    client.post(f"/api/payments/{pid}/approve", headers=admin, json={})
    # the consultancy cannot change a paid plan, the admin can edit any field of the term, plan included
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a, json={"plan_code": "PLAN_3"}).status_code == 409
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin,
                     json={"plan_code": "PLAN_3", "designation": "Trainee", "employee_code": "VO-1"})
    assert r.status_code == 200, r.text
    t = r.json()
    assert (t["plan_code"], t["payment_status"], t["designation"], t["employee_code"]) == ("PLAN_3", "APPROVED", "Trainee", "VO-1")
    assert r.json()["requests_created"] == 1  # Plan 3 adds Payslip; Experience Letter was already requested
    types = sorted(q["letter_type"] for q in client.get(f"/api/letter-requests?employee_id={eid}", headers=admin).json()["items"])
    assert types == ["Experience Letter", "Payslip"]
    assert _request(client, cons_a, eid, tid, "Payslip").status_code == 201  # the new plan applies to the term
    # editing other fields raises nothing
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", headers=admin, json={"department": "Ops"})
    assert r.json()["requests_created"] == 0


def test_reject_needs_reason_and_allows_resubmission(client, admin, user_a):
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid, tid = _register(client, user_a, "PLAN_1")
    pid = _pay(client, user_a, eid, tid, "111122223333").json()["payment"]["id"]
    assert client.post(f"/api/payments/{pid}/reject", headers=admin, json={}).status_code == 422
    r = client.post(f"/api/payments/{pid}/reject", headers=admin, json={"note": "Amount not received"})
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    assert r.json()["requests_cancelled"] == 0  # no templates in this test, so nothing was requested
    assert client.get(f"/api/employees/{eid}", headers=user_a).json()["terms"][0]["payment_status"] == "REJECTED"
    # after a rejection the plan may change again; the same UTR cannot be reused, a new one can
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", headers=user_a, json={"plan_code": "PLAN_2"}).status_code == 200
    assert _pay(client, user_a, eid, tid, "111122223333").status_code == 409
    r = _pay(client, user_a, eid, tid, "111122224444")
    assert r.status_code == 201 and r.json()["payment"]["amount"] == "2000.00"


def test_payment_history_is_scoped(client, admin, cons_a, cons_b, user_a):
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid, tid = _register(client, cons_a)
    _pay(client, cons_a, eid, tid, "565656565656")
    uid, utid = _register(client, user_a, "PLAN_1")
    _pay(client, user_a, uid, utid, "676767676767")
    assert [p["utr_number"] for p in client.get("/api/payments", headers=cons_a).json()["items"]] == ["565656565656"]
    assert [p["utr_number"] for p in client.get("/api/payments", headers=user_a).json()["items"]] == ["676767676767"]
    assert client.get("/api/payments", headers=cons_b).json()["total"] == 0
    assert client.get("/api/payments", headers=admin).json()["total"] == 2
    # reviewing stays admin-only
    pid = client.get("/api/payments", headers=cons_a).json()["items"][0]["id"]
    assert client.post(f"/api/payments/{pid}/approve", headers=cons_a, json={}).status_code == 403


def test_every_payment_tab_has_a_count(client, admin, cons_a, user_a):
    """Each status tab shows its count for admin, consultancy and user, whichever tab is open."""
    client.put("/api/settings", headers=admin, json={"values": UPI})
    paid = []
    for utr in ("101010101010", "202020202020", "303030303030"):
        eid, tid = _register(client, cons_a)
        paid.append(_pay(client, cons_a, eid, tid, utr).json()["payment"]["id"])
    uid, utid = _register(client, user_a, "PLAN_1")
    _pay(client, user_a, uid, utid, "404040404040")
    client.post(f"/api/payments/{paid[0]}/approve", headers=admin, json={})
    client.post(f"/api/payments/{paid[1]}/reject", headers=admin, json={"note": "Not received"})

    def counts(who, **params):
        return client.get("/api/payments", headers=who, params=params).json()["status_counts"]

    assert counts(admin, status="PENDING") == {"ALL": 4, "PENDING": 2, "APPROVED": 1, "REJECTED": 1}
    assert counts(cons_a) == counts(cons_a, status="REJECTED") == {"ALL": 3, "PENDING": 1, "APPROVED": 1, "REJECTED": 1}
    assert counts(user_a, status="APPROVED") == {"ALL": 1, "PENDING": 1, "APPROVED": 0, "REJECTED": 0}
    # the search narrows the counts too
    assert counts(admin, q="2020202020") == {"ALL": 1, "PENDING": 0, "APPROVED": 0, "REJECTED": 1}


def test_payment_needs_plan_and_ownership(client, admin, cons_a, cons_b):
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid = client.post("/api/employees", headers=cons_a, json={"full_name": "No Plan"}).json()["id"]
    tid = client.post(f"/api/employees/{eid}/terms", headers=cons_a, json={"designation": "Intern"}).json()["id"]
    r = _pay(client, cons_a, eid, tid, "123412341234")
    assert r.status_code == 422 and r.json()["error"]["code"] == "PLAN_REQUIRED"
    assert client.get(f"/api/employees/{eid}/terms/{tid}/payment-qr", headers=cons_a).status_code == 422
    assert client.get(f"/api/employees/{eid}/terms/{tid}/payment-qr", headers=cons_b).status_code == 404
    r = client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a, json={"plan_code": "NOPE"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PLAN"


def test_qr_needs_upi_id_and_settings_validate_it(client, admin, cons_a):
    eid, tid = _register(client, cons_a)
    r = client.get(f"/api/employees/{eid}/terms/{tid}/payment-qr", headers=cons_a)
    assert r.status_code == 409 and r.json()["error"]["code"] == "UPI_NOT_CONFIGURED"
    assert client.put("/api/settings", headers=admin, json={"values": {"payments.upi_id": "not a upi"}}).status_code == 422


def test_admin_records_payment_directly(client, admin, cons_a):
    eid, tid = _register(client, cons_a)
    r = client.post(f"/api/employees/{eid}/terms/{tid}/payments", headers=admin, json={"plan_code": "PLAN_7", "note": "Paid in cash"})
    assert r.status_code == 201 and r.json()["payment"]["status"] == "APPROVED"
    term = client.get(f"/api/employees/{eid}", headers=cons_a).json()["terms"][0]
    assert term["plan_code"] == "PLAN_7" and term["payment_status"] == "APPROVED"
    # consultancy cannot change a paid plan
    assert client.patch(f"/api/employees/{eid}/terms/{tid}", headers=cons_a, json={"plan_code": "PLAN_1"}).status_code == 409


def test_exempt_employees_have_no_limits():
    assert plans.check_request(None, plans.EXEMPT, "Payslip") is None
    assert plans.allowed_letter_types(None, plans.EXEMPT) is None
    # letter types that no plan mentions are never blocked by a plan
    assert plans.check_request("PLAN_1", plans.APPROVED, "Some Custom Letter") is None


# ---------------------------------------------------------------- QR encoder
def _read_back(m: list[list[bool]]) -> bytes:
    """Decode our own symbol (format bits -> unmask -> zigzag -> de-interleave -> byte segment) and check every block's RS."""
    size = len(m)
    ver = (size - 17) // 4
    fmt = 0
    for i in range(6):
        fmt |= m[i][8] << i
    fmt |= m[7][8] << 6 | m[8][8] << 7 | m[8][7] << 8
    for i in range(9, 15):
        fmt |= m[8][14 - i] << i
    mask = ((fmt ^ 0x5412) >> 10) & 7
    assert qr.format_bits(mask) == fmt
    ref = qr._Matrix(ver)
    ref.draw_function_patterns()
    for y in range(size):  # function patterns must be exactly where the standard puts them
        for x in range(size):
            if ref.func[y][x] and not (y == 8 or x == 8):
                assert ref.mod[y][x] == m[y][x], (x, y)
    probe = qr._Matrix(ver)
    probe.func = ref.func
    probe.mod = [row[:] for row in m]
    probe.apply_mask(mask)
    bits = []
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                if not ref.func[y][x]:
                    bits.append(int(probe.mod[y][x]))
        right -= 2
    raw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) // 8 * 8, 8)]
    nb, ecc = qr._NUM_BLOCKS[ver], qr._ECC_PER_BLOCK[ver]
    total = qr._raw_modules(ver) // 8
    short = total // nb
    nshort = nb - total % nb
    lens = [short - ecc + (0 if i < nshort else 1) for i in range(nb)]
    blocks: list[list[int]] = [[] for _ in range(nb)]
    k = 0
    for i in range(max(lens)):
        for b in range(nb):
            if i < lens[b]:
                blocks[b].append(raw[k])
                k += 1
    eccs: list[list[int]] = [[] for _ in range(nb)]
    for _ in range(ecc):
        for b in range(nb):
            eccs[b].append(raw[k])
            k += 1
    for b in range(nb):
        assert qr.rs_remainder(blocks[b], ecc) == eccs[b]
    data = [x for blk in blocks for x in blk]
    bitstr = "".join(f"{x:08b}" for x in data)
    assert bitstr[:4] == "0100"
    cbits = 8 if ver <= 9 else 16
    n = int(bitstr[4:4 + cbits], 2)
    start = 4 + cbits
    return bytes(int(bitstr[start + 8 * i:start + 8 * i + 8], 2) for i in range(n))


@pytest.mark.parametrize("text", [
    "HELLO WORLD",
    "upi://pay?pa=supportdocs@okaxis&pn=Support%20Docs&am=30000.00&cu=INR&tn=REG12%20Plan%207",
    "x" * 300,
])
def test_qr_round_trip(text):
    assert _read_back(qr.encode(text)) == text.encode()


def test_qr_reed_solomon_reference_vector():
    # ISO 18004 / thonky.com worked example: "HELLO WORLD", version 1-M
    data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
    assert qr.rs_remainder(data, 10) == [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]


def test_consultancy_registers_with_destination_country(client, cons_a):
    r = client.post("/api/employees", headers=cons_a, json={"full_name": "Ravi Kumar", "destination_country": "Canada"})
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["destination_country"], e["employment_status"], e["designation"]) == ("Canada", "ACTIVE", None)
    r = client.patch(f"/api/employees/{e['id']}", headers=cons_a, json={"destination_country": "Germany"})
    assert r.json()["destination_country"] == "Germany"


def _notes(client, who, category="payment"):
    return client.get(f"/api/notifications?category={category}", headers=who).json()["items"]


def test_payment_notifications_open_payment_history(client, admin, cons_a, company):
    _template(client, admin, company, "Experience Letter")
    client.put("/api/settings", headers=admin, json={"values": UPI})
    eid, tid = _register(client, cons_a, "PLAN_2")
    _pay(client, cons_a, eid, tid, "919191919191")
    # the payer gets a receipt, the admin a task; both open Payment history
    (mine,) = _notes(client, cons_a)
    assert mine["title"] == "Payment submitted" and mine["link"] == "payments"
    assert "₹2,000" in mine["message"] and "1 document request " in mine["message"]
    task = next(n for n in _notes(client, admin) if n["title"] == "Payment to verify")
    assert task["link"] == "payments"
    # no separate "requests submitted" notice pointing at the request list
    assert not [n for n in _notes(client, cons_a, "request") if n["title"] == "Requests submitted"]
    pid = client.get("/api/payments", headers=cons_a).json()["items"][0]["id"]
    client.post(f"/api/payments/{pid}/reject", headers=admin, json={"note": "UTR not found"})
    rejected = _notes(client, cons_a)[0]
    assert rejected["title"] == "Payment not verified" and rejected["link"] == "payments"
    assert "UTR not found" in rejected["message"] and "1 document request sent with it was withdrawn" in rejected["message"]
    _pay(client, cons_a, eid, tid, "929292929292")
    pid = client.get("/api/payments?status=PENDING", headers=cons_a).json()["items"][0]["id"]
    client.post(f"/api/payments/{pid}/approve", headers=admin, json={})
    verified = _notes(client, cons_a)[0]
    assert verified["title"] == "Payment verified" and verified["link"] == "payments" and verified["kind"] == "success"
