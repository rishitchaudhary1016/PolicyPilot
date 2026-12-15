"""Promises #5-#6: HR inbox flow, notifications, saved answers and staleness."""
from conftest import LEAVE_A


def _inbox(a):
    return a.client.get("/api/inbox", headers=a.hr).json()


def test_similar_questions_grouped_and_answered_once(make_company):
    a = make_company("Alpha Corp")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    a.ask("Is there a work from home internet allowance?", who=a.emp)
    a.ask("Is there an internet allowance for work from home?", who=a.emp2)
    a.ask("Can I bring my dog to the office?", who=a.emp)
    inbox = _inbox(a)
    assert inbox["total"] == 3
    sizes = sorted(g["count"] for g in inbox["groups"])
    assert sizes == [1, 2]
    wfh = next(g for g in inbox["groups"] if g["count"] == 2)
    assert wfh["askers"] == 2
    assert all("asker_name" in q for q in wfh["questions"])

    # HR answers only the WFH group; the dog question is skipped and stays
    r = a.client.post("/api/inbox/answer", json={"answers": [
        {"question_ids": wfh["question_ids"], "answer": "Yes, Rs. 1,000 per month for internet.", "save_for_future": True},
    ]}, headers=a.hr)
    assert r.json() == {"answered": 2, "saved_for_future": 1}
    left = _inbox(a)
    assert left["total"] == 1 and "dog" in left["groups"][0]["representative"]

    # both askers see the answer + a notification
    for who in (a.emp, a.emp2):
        mine = a.client.get("/api/questions/mine", headers=who).json()
        wfh_q = next(q for q in mine if "internet" in q["text"])
        assert wfh_q["status"] == "answered_hr" and "1,000" in wfh_q["answer"]
        assert wfh_q["sources"][0]["label"].startswith("HR answer")
        notes = a.client.get("/api/notifications", headers=who).json()
        assert notes["unread"] >= 1 and any(n["kind"] == "hr_answer" for n in notes["items"])


def test_empty_answers_are_not_sent(make_company):
    a = make_company("Alpha Corp")
    q = a.ask("Can I bring my dog to the office?")
    r = a.client.post("/api/inbox/answer", json={"answers": [
        {"question_ids": [q["id"]], "answer": "   "}]}, headers=a.hr)
    assert r.json()["answered"] == 0
    assert _inbox(a)["total"] == 1


def test_saved_answer_reused_for_similar_question(make_company):
    a = make_company("Alpha Corp")
    q = a.ask("Can I bring my dog to the office?")
    a.client.post("/api/inbox/answer", json={"answers": [
        {"question_ids": [q["id"]], "answer": "No pets, except service animals.", "save_for_future": True}]},
        headers=a.hr)
    r = a.ask("Can I bring my dog to office?", who=a.emp2)
    assert r["status"] == "answered_cache"
    assert r["answer"] == "No pets, except service animals."
    assert r["sources"][0]["type"] == "hr_answer" and r["sources"][0]["label"].startswith("HR answer, ")
    assert _inbox(a)["total"] == 0


def test_unsaved_personal_answer_not_reused(make_company):
    a = make_company("Alpha Corp")
    q = a.ask("Can I bring my dog to the office?")
    a.client.post("/api/inbox/answer", json={"answers": [
        {"question_ids": [q["id"]], "answer": "For you, yes - doctor's note received.", "save_for_future": False}]},
        headers=a.hr)
    assert a.client.get("/api/saved-answers", headers=a.hr).json() == []
    r = a.ask("Can I bring my dog to the office?", who=a.emp2)
    assert r["status"] == "pending_hr"


def test_saved_answer_flagged_stale_when_related_document_changes(make_company):
    a = make_company("Alpha Corp")
    q = a.ask("How much is the work from home internet allowance?")
    a.client.post("/api/inbox/answer", json={"answers": [
        {"question_ids": [q["id"]], "answer": "There is no allowance currently.", "save_for_future": True}]},
        headers=a.hr)
    # cache works before the change
    assert a.ask("How much is the work from home internet allowance?", who=a.emp2)["status"] == "answered_cache"

    up = a.upload("wfh.md", "# Work From Home Policy\n## Allowance\n"
                  "Employees working from home receive an internet allowance of Rs. 1,500 per month.",
                  "Work From Home Policy")
    assert up.json()["stale_answers"] == 1
    saved = a.client.get("/api/saved-answers", headers=a.hr).json()[0]
    assert saved["needs_review"] is True and "Work From Home Policy" in saved["review_reason"]
    notes = a.client.get("/api/notifications", headers=a.hr).json()["items"]
    assert any(n["kind"] == "stale_answer" for n in notes)

    # while flagged, the stale answer is NOT served; the new document answers instead
    r = a.ask("How much is the work from home internet allowance?", who=a.emp2)
    assert r["status"] == "answered_docs" and "1,500" in r["answer"]

    # HR edits the saved answer -> trusted again
    a.client.patch(f"/api/saved-answers/{saved['id']}",
                   json={"answer": "Rs. 1,500 per month, see the WFH policy."}, headers=a.hr)
    assert a.client.get("/api/saved-answers", headers=a.hr).json()[0]["needs_review"] is False


def test_unrelated_document_does_not_flag_saved_answer(make_company):
    a = make_company("Alpha Corp")
    q = a.ask("Can I bring my dog to the office?")
    a.client.post("/api/inbox/answer", json={"answers": [
        {"question_ids": [q["id"]], "answer": "No pets.", "save_for_future": True}]}, headers=a.hr)
    up = a.upload("leave.md", LEAVE_A, "Leave Policy")
    assert up.json()["stale_answers"] == 0


def test_notifications_mark_read(make_company):
    a = make_company("Alpha Corp")
    a.ask("Can I bring my dog to the office?")
    assert a.client.get("/api/notifications", headers=a.hr).json()["unread"] == 1
    a.client.post("/api/notifications/read", json={}, headers=a.hr)
    assert a.client.get("/api/notifications", headers=a.hr).json()["unread"] == 0


def test_answers_are_not_saved_unless_hr_ticks_save(make_company):
    a = make_company("Acme")
    q = a.ask("Is there a gym membership benefit?")
    a.client.post("/api/inbox/answer", json={"answers": [{"question_ids": [q["id"]], "answer": "Um, no."}]},
                  headers=a.hr)
    assert a.client.get("/api/saved-answers", headers=a.hr).json() == []
    assert a.ask("Is there a gym membership benefit?", a.emp2)["status"] == "pending_hr"
