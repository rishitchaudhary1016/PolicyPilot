"""The question-answering pipeline (RAG = Retrieval-Augmented Generation).

    question
      -> embed it (turn into a vector)
      -> 1. a saved HR answer that matches?      -> answer instantly ("HR answer, <date>")
      -> 2. search this company's passages (pgvector)
            best match too weak?                 -> not found
      -> 3. Gemini writes an answer ONLY from those passages, with citations
            Gemini says "not in the passages"?   -> not found
      -> not found: send to the HR Questions Inbox and tell the employee
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import Question, User, utcnow
from .ai import get_ai
from .notify import notify_roles
from .retrieval import find_saved_answer, search_chunks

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


def ask_question(db: Session, user: User, text: str, notify_hr: bool = True) -> AskResult:
    ai = get_ai()
    t0 = time.perf_counter()
    text = text.strip()
    qvec = ai.embed([text], kind="query")[0]

    q = Question(company_id=user.company_id, asker_id=user.id, text=text, embedding=qvec,
                 embed_model=ai.embed_model, status="pending_hr")

    # 1) Saved HR answers (the cache)
    saved, _ = find_saved_answer(db, user.company_id, qvec)
    if saved is not None:
        saved.times_used += 1
        q.status, q.answer, q.saved_answer_id, q.answered_at = "answered_cache", saved.answer, saved.id, utcnow()
        q.sources = [{"type": "hr_answer", "label": f"HR answer, {saved.created_at:%d %b %Y}",
                      "saved_answer_id": saved.id, "date": saved.created_at.isoformat()}]
        return _finish(db, q, t0, None)

    # 2) + 3) Retrieve passages, then generate a grounded answer
    hits = search_chunks(db, user.company_id, user.role, qvec, k=6)
    if hits and hits[0].score >= ai.thresholds.retrieve_min:
        res = ai.answer(text, [h.as_passage() for h in hits])
        if res.found:
            q.status, q.answer, q.answered_at = "answered_docs", res.answer, utcnow()
            q.sources = [_source(hits[i]) for i in res.citations]
            return _finish(db, q, t0, None)

    # Not found -> HR inbox
    q.status = "pending_hr"
    db.add(q)
    db.flush()
    if notify_hr:
        notify_roles(db, user.company_id, ("owner", "hr"), "new_question",
                     f"New question from {user.name}", text, link="/inbox", exclude_user_id=user.id)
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
