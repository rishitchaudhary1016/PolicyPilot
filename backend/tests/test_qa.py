"""Promises #2-#4: correct cited answers, refusal when not found, access rules, versions."""
from conftest import LEAVE_A

LEAVE_V2 = LEAVE_A.replace("21 days", "24 days")

PAY_BANDS = """# Compensation Bands
## Salary Bands
Band B2 salary range is Rs. 7 lakh to Rs. 12 lakh per year.
"""


def test_answer_cites_document_and_section(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    r = a.ask("How many sick leave days do we get?")
    assert r["status"] == "answered_docs"
    assert "12" in r["answer"]
    src = r["sources"][0]
    assert src["type"] == "document"
    assert src["document_title"] == "Leave Policy"
    assert src["section"] == "Sick Leave"
    assert src["version_no"] == 1


def test_refuses_and_routes_to_hr_when_not_in_documents(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    r = a.ask("What is the gym membership reimbursement?")
    assert r["status"] == "pending_hr"
    assert r["answer"] is None and r["sources"] == []
    assert "sent your question to HR" in r["message"]
    assert "My Questions" in r["message"]
    mine = a.client.get("/api/questions/mine", headers=a.emp).json()
    assert mine[0]["status_label"] == "Waiting for HR"
    # HR gets a notification about the new question
    notes = a.client.get("/api/notifications", headers=a.hr).json()
    assert any(n["kind"] == "new_question" for n in notes["items"])


def test_refuses_with_no_documents_at_all(make_company):
    a = make_company("Alpha Corp")
    assert a.ask("How many days of earned leave do I get?")["status"] == "pending_hr"


def test_hr_only_document_hidden_from_employees(make_company):
    a = make_company("Alpha Corp")
    up = a.upload("bands.md", PAY_BANDS, "Compensation Bands", audience="hr_only")
    doc_id = up.json()["document"]["id"]
    # Employee: no answer, cannot list or open the document
    r = a.ask("What is the salary range for band B2?")
    assert r["status"] == "pending_hr" and r["answer"] is None
    assert a.client.get("/api/documents", headers=a.emp).json() == []
    assert a.client.get(f"/api/documents/{doc_id}", headers=a.emp).status_code == 404
    # HR: gets the answer
    r_hr = a.ask("What is the salary range for band B2?", who=a.hr)
    assert r_hr["status"] == "answered_docs" and "7 lakh" in r_hr["answer"]


def test_new_version_replaces_old_for_answers(make_company):
    a = make_company("Alpha Corp")
    doc_id = a.upload("leave.md", LEAVE_A, "Leave Policy").json()["document"]["id"]
    up = a.upload("leave_v2.md", LEAVE_V2, document_id=doc_id)
    assert up.status_code == 200 and up.json()["version_no"] == 2
    r = a.ask("How many days of earned leave do I get per year?")
    assert "24" in r["answer"] and "21" not in r["answer"]
    assert r["sources"][0]["version_no"] == 2
    detail = a.client.get(f"/api/documents/{doc_id}", headers=a.hr).json()
    assert [v["is_current"] for v in detail["versions"]] == [True, False]


def test_archived_document_not_used(make_company):
    a = make_company("Alpha Corp")
    doc_id = a.upload("leave.md", LEAVE_A, "Leave Policy").json()["document"]["id"]
    assert a.client.delete(f"/api/documents/{doc_id}", headers=a.hr).status_code == 200
    assert a.ask("How many sick leave days do we get?")["status"] == "pending_hr"


def test_upload_validation(make_company):
    a = make_company("Alpha Corp")
    assert a.upload("virus.exe", "MZ...", "Bad").status_code == 400
    assert a.upload("empty.txt", "   \n  ", "Empty").status_code == 400
