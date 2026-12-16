"""The question-answering pipeline (RAG = Retrieval-Augmented Generation).

    question
      -> embed it (turn into a vector)            Gemini busy? -> free offline embedding + backup index
      -> 1. a saved HR answer that matches?      -> answer instantly ("HR answer, <date>")
      -> 2. answer memory: same question, same documents, answered before? -> reuse (no AI request)
      -> 3. search this company's passages (pgvector)
            best match too weak?                 -> not found
      -> 4. Gemini writes an answer ONLY from those passages, with citations
            (daily limit reached? -> the offline engine picks the answer sentences instead)
            Gemini says "not in the passages"?   -> not found
      -> not found: send to the HR Questions Inbox and tell the employee
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import Company, Question, User, utcnow
from . import memory
from .ai import AIUnavailable, get_ai, offline_ai
from .notify import notify_roles
from .retrieval import find_saved_answer, index_ready, search_chunks

NOT_FOUND_MESSAGE = (
    "I couldn't find this in your company's documents, so I've sent your question to HR. "
    "You'll get a notification here when they reply. Track it anytime under My Questions."
)


@dataclass
class AskResult:
    question: Question
    status: str
    answer: str | None
    sources: list[dict] = field(default_factory=list)
    message: str | None = None


def ask_question(db: Session, user: User, text: str, notify_hr: bool = True, qvec=None,
                 use_memory: bool = True, answerer=None) -> AskResult:
    """`answerer` overrides who writes the answer (seeding uses the free offline engine)."""
    ai = get_ai()
    answerer = answerer or ai
    t0 = time.perf_counter()
    text = text.strip()
    company = db.get(Company, user.company_id)

    # Answer memory only matters when answers cost something (a real AI); the offline engine is free.
    mem_key, mem = None, None
    if use_memory and ai.name != "mock":
        mem_key = memory.memory_key(db, company, user.role, text, ai.embed_model)
        mem = memory.lookup(db, mem_key)

    index = ai  # which embedding index we search
    if qvec is None and ai.name != "mock" and not index_ready(db, user.company_id, ai.embed_model):
        # This company's Gemini index isn't complete yet (e.g. just after setup): search the
        # offline backup index, which every document always has. The answer can still use Gemini.
        index = offline_ai()
        qvec = index.embed([text], kind="query")[0]
    if qvec is None:
        if mem is not None and mem.query_embedding is not None:
            qvec = mem.query_embedding  # remembered: no embedding request either
        else:
            try:
                qvec = ai.embed([text], kind="query")[0]
            except AIUnavailable:
                index = offline_ai()
                qvec = index.embed([text], kind="query")[0]

    q = Question(company_id=user.company_id, asker_id=user.id, text=text, embedding=qvec,
                 embed_model=index.embed_model, status="pending_hr")

    # 1) Saved HR answers (the cache)
    saved, _ = find_saved_answer(db, user.company_id, qvec, provider=index, question_text=text)
    if saved is not None:
        saved.times_used += 1
        q.status, q.answer, q.saved_answer_id, q.answered_at = "answered_cache", saved.answer, saved.id, utcnow()
        q.engine = "hr_saved"
        q.sources = [{"type": "hr_answer", "label": f"HR answer, {saved.created_at:%d %b %Y}",
                      "saved_answer_id": saved.id, "date": saved.created_at.isoformat()}]
        return _finish(db, q, t0, None)

    # 2) Answer memory
    if mem is not None:
        if mem.found:
            sources = memory.sources_for_company(db, user.company_id, user.role, mem.sources)
            if sources is not None:
                mem.times_used += 1
                q.status, q.answer, q.answered_at, q.sources = "answered_docs", mem.answer, utcnow(), sources
                q.engine = "memory"
                return _finish(db, q, t0, None)
        else:
            mem.times_used += 1
            q.engine = "memory"
            return _send_to_hr(db, user, q, t0, notify_hr)

    # 3) + 4) Retrieve passages, then generate a grounded answer
    hits = search_chunks(db, user.company_id, user.role, qvec, k=6, provider=index)
    if hits and hits[0].score >= index.thresholds.retrieve_min:
        res = answerer.answer(text, [h.as_passage() for h in hits])
        q.engine = res.engine
        sources = [_source(hits[i]) for i in res.citations] if res.found else []
        if mem_key and res.engine.startswith("gemini"):
            memory.store(db, mem_key, company, text, qvec if index is ai else None, ai.embed_model,
                         res.found, res.answer, sources, res.engine)
        if res.found:
            q.status, q.answer, q.answered_at, q.sources = "answered_docs", res.answer, utcnow(), sources
            return _finish(db, q, t0, None)

    return _send_to_hr(db, user, q, t0, notify_hr)


def _send_to_hr(db: Session, user: User, q: Question, t0: float, notify_hr: bool) -> AskResult:
    q.status = "pending_hr"
    db.add(q)
    db.flush()
    if notify_hr:
        notify_roles(db, user.company_id, ("owner", "hr"), "new_question",
                     f"New question from {user.name}", q.text, link="/inbox", exclude_user_id=user.id)
    return _finish(db, q, t0, NOT_FOUND_MESSAGE)


def _source(hit) -> dict:
    loc = []
    if hit.chunk.page:
        loc.append(f"page {hit.chunk.page}")
    if hit.chunk.section:
        loc.append(f"section \"{hit.chunk.section}\"")
    return {
        "type": "document",
        "document_id": hit.document.id,
        "document_title": hit.document.title,
        "version_no": hit.version.version_no,
        "page": hit.chunk.page,
        "section": hit.chunk.section,
        "label": f"{hit.document.title} (v{hit.version.version_no})" + (f", {', '.join(loc)}" if loc else ""),
        "excerpt": hit.chunk.text[:600],
        "score": round(hit.score, 3),
    }


def _finish(db: Session, q: Question, t0: float, message: str | None) -> AskResult:
    q.latency_ms = int((time.perf_counter() - t0) * 1000)
    if q.id is None:
        db.add(q)
    db.commit()
    return AskResult(question=q, status=q.status, answer=q.answer, sources=q.sources or [], message=message)
