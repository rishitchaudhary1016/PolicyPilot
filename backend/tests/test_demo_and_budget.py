"""Live demo + free-tier protections: budget guard, offline fallback, backup index,
answer memory, sandboxes, role switching and fair-use caps."""
from __future__ import annotations

import time
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.models import Chunk, Company as CompanyRow, Question
from app.seed import seed_company
from app.services import ai as ai_mod
from app.services.ai import AIUnavailable, DailyBudget, GeminiProvider, MockProvider, set_ai

from conftest import LEAVE_A, LEAVE_B, Company


class FakeGemini(MockProvider):
    """Behaves like the Gemini provider (its own index, 'gemini' answers) but runs offline."""

    name = "gemini"
    embed_model = "fake-gemini-768"

    def __init__(self):
        super().__init__()
        self.answer_calls = 0
        self.embed_down = False

    def embed(self, texts, kind="document"):
        if self.embed_down:
            raise AIUnavailable("embedding limit reached")
        return super().embed(texts, kind)

    def answer(self, question, passages):
        self.answer_calls += 1
        res = super().answer(question, passages)
        res.engine = "gemini:fake"
        return res


def _bare_gemini(models=("model-a", "model-b"), limit=5, reserve=3) -> GeminiProvider:
    """A GeminiProvider without a network client (we only test its request routing)."""
    g = object.__new__(GeminiProvider)
    g.models = list(models)
    g.model = g.models[0]
    g.budgets = {m: DailyBudget(limit, reserve) for m in g.models}
    g._fallback = MockProvider()
    g.extras_offline = False
    g.fallback_count = g.calls = g.embed_calls = 0
    g._topic_cache = {}
    g._embed_blocked_day = None
    return g


DAILY_429 = ("429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'details': [{'quotaId': "
             "'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'quotaValue': '20'}]}}")


# ------------------------------------------------------------- budget guard
def test_daily_limit_moves_to_next_model_without_waiting():
    g = _bare_gemini()
    tried = []

    def call(model):
        tried.append(model)
        if model == "model-a":
            raise RuntimeError(DAILY_429)
        return "ok"

    t0 = time.perf_counter()
    assert g._chat(call, "answer") == ("ok", "model-b")
    assert time.perf_counter() - t0 < 1.0          # never sleeps on a daily limit
    assert tried == ["model-a", "model-b"]
    assert g.budgets["model-a"].exhausted
    # model-a is not tried again today
    tried.clear()
    g._chat(call, "answer")
    assert tried == ["model-b"]


def test_budget_stops_before_google_refuses_and_reserves_answers():
    g = _bare_gemini(models=("only",), limit=3, reserve=2)
    calls = []
    call = lambda m: calls.append(m) or "ok"
    g._chat(call, "extra")                      # extras may use limit - reserve = 1
    with pytest.raises(AIUnavailable):
        g._chat(call, "extra")
    g._chat(call, "answer")                     # answers may use the rest
    g._chat(call, "answer")
    with pytest.raises(AIUnavailable):
        g._chat(call, "answer")
    assert len(calls) == 3                      # the refused calls never reached "Google"


def test_answer_falls_back_to_offline_engine_when_gemini_is_out():
    g = _bare_gemini(limit=0, reserve=0)
    passages = [{"text": "Employees get 21 days of earned leave per year.", "title": "Leave Policy",
                 "version_no": 1, "page": None, "section": "Earned Leave"}]
    res = g.answer("How many days of earned leave do I get?", passages)
    assert res.found and "21" in res.answer
    assert res.engine == "offline"
    assert g.fallback_count == 1


def test_extras_use_offline_engine_while_seeding():
    g = _bare_gemini()
    g.extras_offline = True
    g._chat = lambda *a, **k: pytest.fail("seeding must not send Gemini requests")
    g.check_conflict("Leave is 21 days.", "Leave is 18 days.", "A", "B")
    g.summarize_changes("Leave Policy", [{"type": "changed", "old": "18 days", "new": "21 days"}])
    g.topic_label(["Is there a gym?", "Gym membership?"])


# ------------------------------------------- backup index + answer memory
def test_backup_index_answers_when_gemini_embeddings_are_down(client):
    fake = FakeGemini()
    set_ai(fake)
    acme = Company(client, "Acme")
    assert acme.upload("leave.md", LEAVE_A, "Leave Policy").status_code == 200
    with SessionLocal() as s:  # every passage is stored for both engines
        models = set(s.execute(select(Chunk.embed_model)).scalars())
    assert models == {"fake-gemini-768", "mock-hash-v1"}

    fake.embed_down = True
    r = acme.ask("How many days of earned leave do I get per year?")
    assert r["status"] == "answered_docs" and "21" in r["answer"]
    # and the upload of a new document says "busy" instead of crashing
    assert acme.upload("x.md", "# X\nSomething.", "X").status_code == 503


def test_answer_memory_reuses_answers_and_expires_with_new_versions(client):
    fake = FakeGemini()
    set_ai(fake)
    acme = Company(client, "Acme")
    doc = acme.upload("leave.md", LEAVE_A, "Leave Policy").json()["document"]
    q = "How many days of earned leave do I get per year?"
    first = acme.ask(q, acme.emp)
    second = acme.ask(q, acme.emp2)
    assert first["engine"] == "gemini:fake" and second["engine"] == "memory"
    assert second["answer"] == first["answer"] and second["sources"][0]["document_id"] == doc["id"]
    assert fake.answer_calls == 1

    # new version -> documents changed -> the remembered answer must not be used
    acme.upload("leave_v2.md", LEAVE_B, document_id=doc["id"])
    third = acme.ask(q, acme.emp)
    assert third["engine"] == "gemini:fake" and fake.answer_calls == 2
    assert "30" in third["answer"]


def test_answer_memory_is_never_shared_between_real_companies(client):
    fake = FakeGemini()
    set_ai(fake)
    a, b = Company(client, "Acme"), Company(client, "Globex")
    a.upload("leave.md", LEAVE_A, "Leave Policy")
    b.upload("leave.md", LEAVE_A, "Leave Policy")   # identical document, different company
    q = "How many days of earned leave do I get per year?"
    a.ask(q)
    assert b.ask(q)["engine"] == "gemini:fake"     # Globex pays for its own answer
    assert fake.answer_calls == 2


# --------------------------------------------------------------- sandboxes
TEMPLATE = {
    "key": "testco", "name": "TestCo", "domain": "testco.demo",
    "people": [("Olivia Owner", "owner"), ("Harry Hr", "hr"), ("Emma Emp", "employee"), ("Ed Emp", "employee")],
    "docs": [("leave_policy_v2.md", "Leave Policy", "everyone", None),
             ("compensation_bands_hr_only.md", "Compensation Bands", "hr_only", None)],
    "samples": {"employee": [{"q": "How many days of earned leave do I get per year?", "shows": "x"}], "hr": []},
    "activity": [("Ed Emp", "Do we get any WFH allowance for internet?")],
    "hr_answers": [],
}


def _seed_template():
    from app.seed import COMPANIES

    with SessionLocal() as s:
        TEMPLATE_FILES = {**TEMPLATE, "key": "infosphere"}  # reuse Infosphere's files on disk
        res = seed_company(s, TEMPLATE_FILES, with_activity=True, as_template=True)
        res["company"].template_key = "testco"
        s.commit()
    assert COMPANIES  # the real templates still exist in the module


def _start(client):
    r = client.post("/api/demo/start", json={"template": "testco"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]


def test_sandboxes_are_private_copies_and_templates_are_locked(client):
    _seed_template()
    v1, user1 = _start(client)
    v2, _ = _start(client)
    assert user1["is_demo"] and user1["role"] == "employee"
    sess = client.get("/api/demo/session", headers=v1).json()
    assert [p["role"] for p in sess["people"]][:1] == ["employee"] and sess["samples"]["employee"]

    # Visitor 1 asks a missing question and answers it as HR
    q = "Is there a work from home allowance for internet bills?"
    assert client.post("/api/ask", json={"question": q}, headers=v1).json()["status"] == "pending_hr"
    hr = next(p for p in sess["people"] if p["role"] == "hr")
    v1_hr = {"Authorization": "Bearer " + client.post("/api/demo/switch", json={"user_id": hr["id"]},
                                                      headers=v1).json()["access_token"]}
    group = client.get("/api/inbox", headers=v1_hr).json()["groups"][0]
    client.post("/api/inbox/answer", headers=v1_hr, json={"answers": [
        {"question_ids": group["question_ids"], "answer": "Yes, Rs 1000 per month.", "save_for_future": True}]})
    assert client.post("/api/ask", json={"question": q}, headers=v1).json()["status"] == "answered_cache"

    # Visitor 2's copy is untouched
    assert client.post("/api/ask", json={"question": q}, headers=v2).json()["status"] == "pending_hr"
    # Employees of a copy still cannot see the HR-only document
    r = client.post("/api/ask", json={"question": "What is the salary range for band B2?"}, headers=v2).json()
    assert r["status"] == "pending_hr"
    # Nobody can log in to the template itself
    assert client.post("/api/auth/login", json={"email": "emma@testco.demo", "password": "demo1234"}).status_code == 401


def test_switching_people_only_works_inside_your_own_sandbox(client):
    _seed_template()
    v1, _ = _start(client)
    v2, _ = _start(client)
    other_people = client.get("/api/demo/session", headers=v2).json()["people"]
    assert client.post("/api/demo/switch", json={"user_id": other_people[0]["id"]}, headers=v1).status_code == 404
    real = Company(client, "Acme")   # a real workspace never allows switching
    assert client.post("/api/demo/switch", json={"user_id": 1}, headers=real.emp).status_code == 404
    assert client.get("/api/demo/session", headers=real.emp).status_code == 404


def test_sandboxes_share_answer_memory_but_cite_their_own_documents(client):
    fake = FakeGemini()
    set_ai(fake)
    _seed_template()
    v1, _ = _start(client)
    v2, _ = _start(client)
    q = "How many days of earned leave do I get per year?"
    a1 = client.post("/api/ask", json={"question": q}, headers=v1).json()
    a2 = client.post("/api/ask", json={"question": q}, headers=v2).json()
    assert a1["engine"] == "gemini:fake" and a2["engine"] == "memory" and fake.answer_calls == 1
    assert a1["sources"][0]["document_id"] != a2["sources"][0]["document_id"]
    docs_v2 = {d["id"] for d in client.get("/api/documents", headers=v2).json()}
    assert a2["sources"][0]["document_id"] in docs_v2


def test_expired_sandboxes_are_deleted(client):
    _seed_template()
    _start(client)
    with SessionLocal() as s:
        sb = s.execute(select(CompanyRow).where(CompanyRow.is_sandbox.is_(True))).scalar_one()
        sb.expires_at = sb.created_at - timedelta(hours=1)
        s.commit()
        sid = sb.id
    _start(client)  # starting a new demo cleans up expired ones
    with SessionLocal() as s:
        sandboxes = s.execute(select(CompanyRow).where(CompanyRow.is_sandbox.is_(True))).scalars().all()
        assert len(sandboxes) == 1                       # only the new one is left
        assert sandboxes[0].expires_at > sandboxes[0].created_at
        # (SQLite may reuse the old id for the new copy, so count its questions: only the template's copy)
        template_qs = s.scalar(select(func.count()).select_from(Question).where(
            Question.company_id == s.execute(select(CompanyRow.id).where(CompanyRow.is_template.is_(True))).scalar()))
        assert s.scalar(select(func.count()).select_from(Question).where(
            Question.company_id == sandboxes[0].id)) == template_qs
    assert sid


def test_fair_use_cap_per_person(client, monkeypatch):
    monkeypatch.setattr(settings, "questions_per_user_per_day", 2)
    acme = Company(client, "Acme")
    acme.upload("leave.md", LEAVE_A, "Leave Policy")
    acme.ask("How many days of earned leave do I get?")
    acme.ask("How many sick days do I get?")
    r = client.post("/api/ask", json={"question": "Third question?"}, headers=acme.emp)
    assert r.status_code == 429 and "limit" in r.json()["detail"]


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    from app import config

    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("GEMINI_DAILY_BUDGET", "")
    s = config.Settings()
    assert s.database_url.startswith("sqlite:///") and s.gemini_daily_budget == 18


def test_offline_singleton_is_independent_of_main_provider():
    set_ai(FakeGemini())
    assert ai_mod.offline_ai().embed_model == "mock-hash-v1"
    set_ai(MockProvider())


def test_pages_cannot_be_framed_by_other_sites(client):
    r = client.get("/api/health")
    assert r.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert r.headers["x-frame-options"] == "DENY"


def test_every_demo_company_has_its_planted_contradiction(client):
    """Each fictional company has one deliberate contradiction; the free offline checker must find
    all of them (a too-low check limit once silently missed Infosphere's)."""
    from app.models import Contradiction
    from app.seed import COMPANIES

    with SessionLocal() as s:
        for spec in COMPANIES:
            seed_company(s, spec, with_activity=False)
        s.commit()
        found = sorted(c.explanation for c in s.query(Contradiction).filter(Contradiction.status == "open"))
    assert len(found) == 3
    for a, b in (("21", "18"), ("5000", "4000"), ("10", "12")):
        assert any(f"says {a} " in e and f"says {b} " in e for e in found), found


def test_first_start_needs_no_gemini_and_index_is_built_later(client):
    """Seeding makes zero Gemini requests (so a cold start can't fail on a rate limit). Until the
    Gemini index exists, questions use the offline backup index; backfill_index adds it later."""
    from app.services.documents import backfill_index
    from app.services.retrieval import index_ready

    fake = FakeGemini()
    fake.embed_down = True                   # Gemini embeddings unavailable during setup
    set_ai(fake)
    _seed_template()
    assert fake.answer_calls == 0
    v1, _ = _start(client)
    r = client.post("/api/ask", json={"question": "How many days of earned leave do I get per year?"},
                    headers=v1).json()
    assert r["status"] == "answered_docs"     # offline index used, answer still written by "Gemini"
    with SessionLocal() as s:
        template_id = s.execute(select(CompanyRow.id).where(CompanyRow.is_template.is_(True))).scalar()
        assert not index_ready(s, template_id, fake.embed_model)
        fake.embed_down = False
        assert backfill_index(s) > 0
        assert index_ready(s, template_id, fake.embed_model)


def test_slow_model_is_skipped_at_once_for_the_next_one():
    g = _bare_gemini()
    tried = []

    def call(model):
        tried.append(model)
        if model == "model-a":
            raise RuntimeError("ReadTimeout: The read operation timed out")
        return "ok"

    t0 = time.perf_counter()
    assert g._chat(call, "answer") == ("ok", "model-b")
    assert time.perf_counter() - t0 < 1.0          # no retry or wait on the slow model
    assert tried == ["model-a", "model-b"]


def test_half_made_demo_company_is_created_again(client):
    from app.models import DocumentVersion
    from app.seed import COMPANIES, seed_missing

    spec = COMPANIES[0]
    with SessionLocal() as db:
        seed_company(db, spec, with_activity=True, as_template=True)
        db.commit()
        tpl = db.execute(select(CompanyRow).where(CompanyRow.template_key == spec["key"])).scalar_one()
        assert tpl.is_template
        versions = db.scalar(select(func.count()).select_from(DocumentVersion)
                             .where(DocumentVersion.company_id == tpl.id))
        assert versions == len(spec["docs"])
        # simulate a server restart in the middle of seeding: the company never got marked complete
        tpl.is_template = False
        db.commit()
        made = seed_missing(db)
        assert spec["name"] in made and len(made) == len(COMPANIES)   # the others were missing too
        assert seed_missing(db) == []                                   # complete now: nothing to do
        rows = db.execute(select(CompanyRow).where(CompanyRow.template_key == spec["key"],
                                                   CompanyRow.is_sandbox.is_(False))).scalars().all()
        assert len(rows) == 1 and rows[0].is_template
        assert client.get("/api/health").json()["setup"] == "done"
