"""Promises #7-#8 + contradictions: alerts, missing-answers report, what-changed."""
from conftest import LEAVE_A

HANDBOOK_CONFLICT = """# Employee Handbook
## Leave Summary
Employees are entitled to 18 days of earned leave per calendar year.
## Dress Code
Business casual from Monday to Thursday.
"""


def test_contradiction_detected_between_documents(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    up = a.upload("handbook.md", HANDBOOK_CONFLICT, "Employee Handbook").json()
    assert len(up["contradictions"]) == 1
    items = a.client.get("/api/contradictions", headers=a.hr).json()
    assert len(items) == 1
    c = items[0]
    assert {c["a"]["title"], c["b"]["title"]} == {"Leave Policy", "Employee Handbook"}
    assert "18" in c["explanation"] and "21" in c["explanation"]
    assert any(n["kind"] == "contradiction" for n in a.client.get("/api/notifications", headers=a.hr).json()["items"])


def test_no_false_contradiction_for_different_leave_types(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    up = a.upload("hb.md", "# Handbook\n## Casual Leave\nEmployees get 8 days of casual leave per year.", "Handbook")
    assert up.json()["contradictions"] == []


def test_contradiction_becomes_obsolete_when_fixed(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    hb = a.upload("handbook.md", HANDBOOK_CONFLICT, "Employee Handbook").json()
    fixed = HANDBOOK_CONFLICT.replace("18 days", "21 days")
    up = a.upload("handbook_v2.md", fixed, document_id=hb["document"]["id"]).json()
    assert up["contradictions"] == []
    assert a.client.get("/api/contradictions", headers=a.hr).json() == []
    assert len(a.client.get("/api/contradictions?status=obsolete", headers=a.hr).json()) == 1


def test_contradiction_resolve(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    a.upload("handbook.md", HANDBOOK_CONFLICT, "Employee Handbook")
    cid = a.client.get("/api/contradictions", headers=a.hr).json()[0]["id"]
    assert a.client.post(f"/api/contradictions/{cid}/resolve", headers=a.hr).status_code == 200
    assert a.client.get("/api/contradictions", headers=a.hr).json() == []


def test_what_changed_summary_for_employees(make_company):
    a = make_company("Alpha Corp")
    doc_id = a.upload("leave.md", LEAVE_A, "Leave Policy").json()["document"]["id"]
    up = a.upload("leave2.md", LEAVE_A.replace("21 days", "24 days"), document_id=doc_id).json()
    assert "21" in up["change_summary"] and "24" in up["change_summary"]
    updates = a.client.get("/api/updates", headers=a.emp).json()
    latest = updates[0]
    assert latest["kind"] == "updated" and latest["version_no"] == 2
    assert "24" in latest["change_summary"]
    notes = a.client.get("/api/notifications", headers=a.emp).json()["items"]
    assert any(n["kind"] == "policy_update" and "updated" in n["title"] for n in notes)


def test_hr_only_updates_hidden_from_employees(make_company):
    a = make_company("Alpha Corp")
    a.upload("bands.md", "# Bands\nBand B2 pays Rs. 7 lakh to Rs. 12 lakh.", "Bands", audience="hr_only")
    assert a.client.get("/api/updates", headers=a.emp).json() == []
    assert len(a.client.get("/api/updates", headers=a.hr).json()) == 1
    assert all("Bands" not in n["title"] for n in a.client.get("/api/notifications", headers=a.emp).json()["items"])


def test_missing_answers_report_counts_distinct_employees(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    a.ask("Is there a work from home internet allowance?", who=a.emp)
    a.ask("Is there an internet allowance for work from home?", who=a.emp2)
    a.ask("Is there a work from home internet allowance?", who=a.emp)  # same person again
    a.ask("Can I bring my dog to the office?", who=a.emp2)
    a.ask("How many sick leave days do we get?", who=a.emp)  # answered by docs -> not in report
    rep = a.client.get("/api/reports/missing", headers=a.hr).json()
    assert rep["total_questions"] == 4
    top = rep["topics"][0]
    assert top["employees"] == 2 and top["questions"] == 3
    assert "2 employees asked about" in top["summary"] and "not covered" in top["summary"]
    ov = a.client.get("/api/reports/overview", headers=a.hr).json()
    assert ov["answered_docs"] == 1 and ov["pending_hr"] == 4
