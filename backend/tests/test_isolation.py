"""Promise #1: Company A can never see Company B's data."""
from conftest import LEAVE_A, LEAVE_B


def test_answers_only_use_own_company_documents(make_company):
    a = make_company("Alpha Corp")
    b = make_company("Beta Corp")
    assert a.upload("leave.md", LEAVE_A, "Leave Policy").status_code == 200
    assert b.upload("leave.md", LEAVE_B, "Leave Policy").status_code == 200

    ra = a.ask("How many days of earned leave do I get per year?")
    rb = b.ask("How many days of earned leave do I get per year?")
    assert ra["status"] == "answered_docs" and "21" in ra["answer"] and "30" not in ra["answer"]
    assert rb["status"] == "answered_docs" and "30" in rb["answer"] and "21" not in rb["answer"]
    a_doc_ids = {d["id"] for d in a.client.get("/api/documents", headers=a.emp).json()}
    assert all(s["document_id"] in a_doc_ids for s in ra["sources"])


def test_topic_only_in_other_company_is_refused(make_company):
    a = make_company("Alpha Corp")
    b = make_company("Beta Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    b.upload("remote.md", "# Remote Work\nEvery employee receives a remote work allowance of Rs. 5,000 per month.",
             "Remote Work Policy")
    r = a.ask("What is the remote work allowance per month?")
    assert r["status"] == "pending_hr"
    assert r["answer"] is None and "5,000" not in (r["message"] or "")


def test_cannot_read_other_company_documents_by_id(make_company):
    a = make_company("Alpha Corp")
    b = make_company("Beta Corp")
    doc_b = b.upload("leave.md", LEAVE_B, "Leave Policy").json()["document"]["id"]
    c = a.client
    assert c.get(f"/api/documents/{doc_b}", headers=a.hr).status_code == 404
    assert c.get(f"/api/documents/{doc_b}/text", headers=a.owner).status_code == 404
    assert c.patch(f"/api/documents/{doc_b}", json={"title": "x"}, headers=a.hr).status_code == 404
    assert c.delete(f"/api/documents/{doc_b}", headers=a.hr).status_code == 404
    # uploading a "new version" of someone else's document must fail too
    assert a.upload("leave.md", LEAVE_A, document_id=doc_b).status_code == 404
    assert all(d["id"] != doc_b for d in c.get("/api/documents", headers=a.hr).json())


def test_inbox_and_answers_are_isolated(make_company):
    a = make_company("Alpha Corp")
    b = make_company("Beta Corp")
    qb = b.ask("Can I bring my cat to the office?")
    assert qb["status"] == "pending_hr"
    c = a.client
    assert c.get("/api/inbox", headers=a.hr).json()["total"] == 0
    # Alpha HR tries to answer Beta's question by guessing its id
    r = c.post("/api/inbox/answer", json={"answers": [{"question_ids": [qb["id"]], "answer": "Yes"}]}, headers=a.hr)
    assert r.status_code == 404
    mine = c.get("/api/questions/mine", headers=b.emp).json()
    assert mine[0]["status"] == "pending_hr"


def test_saved_answers_notifications_contradictions_isolated(make_company):
    a = make_company("Alpha Corp")
    b = make_company("Beta Corp")
    q = b.ask("Can I bring my cat to the office?")
    b.client.post("/api/inbox/answer", json={"answers": [{"question_ids": [q["id"]], "answer": "No pets.", "save_for_future": True}]},
                  headers=b.hr)
    c = a.client
    assert c.get("/api/saved-answers", headers=a.hr).json() == []
    sid = b.client.get("/api/saved-answers", headers=b.hr).json()[0]["id"]
    assert c.patch(f"/api/saved-answers/{sid}", json={"mark_reviewed": True}, headers=a.hr).status_code == 404
    assert c.delete(f"/api/saved-answers/{sid}", headers=a.hr).status_code == 404
    # Alpha's employee asking the same question must NOT get Beta's saved answer
    r = a.ask("Can I bring my cat to the office?")
    assert r["status"] == "pending_hr"
    assert c.get("/api/notifications", headers=a.emp).json()["items"] == [] or all(
        "No pets" not in n["body"] for n in c.get("/api/notifications", headers=a.emp).json()["items"])
    assert c.get("/api/contradictions?status=all", headers=a.hr).json() == []


def test_token_from_other_company_user_cannot_act_on_members(make_company):
    a = make_company("Alpha Corp")
    b = make_company("Beta Corp")
    b_members = b.client.get("/api/team/members", headers=b.owner).json()
    victim = next(m for m in b_members if m["role"] == "employee")["id"]
    assert a.client.patch(f"/api/team/members/{victim}", json={"role": "hr"}, headers=a.owner).status_code == 404
    assert a.client.delete(f"/api/team/members/{victim}", headers=a.owner).status_code == 404
