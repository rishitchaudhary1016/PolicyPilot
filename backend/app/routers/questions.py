"""Employees: ask a question, see My Questions.
HR: the Questions Inbox (grouped), answering, and saved answers (cache)."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import get_current_user, require_hr
from ..models import Company, Question, SavedAnswer, User, utcnow
from ..services.ai import AIUnavailable, get_ai, offline_ai
from ..services.grouping import group_questions
from ..services.notify import notify
from ..services.qa import ask_question
from ..services.retrieval import mean_vector

router = APIRouter(prefix="/api", tags=["questions"])

STATUS_LABEL = {
    "answered_docs": "Answered from documents",
    "answered_cache": "Answered (saved HR answer)",
    "pending_hr": "Waiting for HR",
    "answered_hr": "Answered by HR",
}


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


def engine_label(engine: str | None) -> str | None:
    if not engine:
        return None
    if engine.startswith("gemini:"):
        return "Written by Gemini from your documents"
    return {"offline": "Offline answer engine (AI daily limit reached or AI not configured)",
            "memory": "Reused answer - same question, same documents (no AI request)",
            "hr_saved": "Saved HR answer", "hr": "Answered by HR"}.get(engine, engine)


def question_out(q: Question, include_asker: bool = False) -> dict:
    out = {"id": q.id, "text": q.text, "status": q.status, "status_label": STATUS_LABEL.get(q.status, q.status),
           "answer": q.answer, "sources": q.sources or [], "created_at": q.created_at.isoformat(),
           "answered_at": q.answered_at.isoformat() if q.answered_at else None, "latency_ms": q.latency_ms,
           "engine": q.engine, "engine_label": engine_label(q.engine)}
    if include_asker:
        out["asker_name"] = q.asker.name if q.asker else "?"
        out["asker_id"] = q.asker_id
    return out


@router.post("/ask")
def ask(body: AskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _check_fair_use(db, user)
    res = ask_question(db, user, body.question)
    return {**question_out(res.question), "message": res.message}


def _check_fair_use(db: Session, user: User) -> None:
    """Per-person and per-demo-copy daily caps, so one visitor cannot use up the AI quota."""
    since = utcnow() - timedelta(hours=24)
    mine = db.scalar(select(func.count()).select_from(Question).where(
        Question.asker_id == user.id, Question.created_at >= since))
    if mine >= settings.questions_per_user_per_day:
        raise HTTPException(429, f"You have asked {mine} questions in the last 24 hours, which is the daily "
                                 "limit. Please try again tomorrow.")
    company = db.get(Company, user.company_id)
    if company is not None and company.is_sandbox:
        demo = db.scalar(select(func.count()).select_from(Question).where(
            Question.company_id == company.id, Question.created_at > company.created_at))
        if demo >= settings.questions_per_sandbox_per_day:
            raise HTTPException(429, "This demo copy has reached its question limit for today. "
                                     "Start a new demo from the login page to keep exploring.")


@router.get("/questions/mine")
def my_questions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Question).where(Question.company_id == user.company_id, Question.asker_id == user.id)
                      .order_by(Question.created_at.desc())).scalars()
    return [question_out(q) for q in rows]


# ----------------------------------------------------------------- HR inbox
@router.get("/inbox")
def inbox(user: User = Depends(require_hr), db: Session = Depends(get_db)):
    pending = list(db.execute(select(Question).where(
        Question.company_id == user.company_id, Question.status == "pending_hr")).scalars())
    groups = group_questions(pending)
    out = []
    for g in groups:
        qs = g.items
        out.append({
            "question_ids": [q.id for q in qs],
            "representative": qs[0].text,
            "count": len(qs),
            "askers": len({q.asker_id for q in qs}),
            "oldest": min(q.created_at for q in qs).isoformat(),
            "questions": [question_out(q, include_asker=True) for q in qs],
        })
    out.sort(key=lambda g: (-g["askers"], g["oldest"]))
    return {"total": len(pending), "groups": out}


class AnswerItem(BaseModel):
    question_ids: list[int] = Field(min_length=1)
    answer: str = Field(min_length=1, max_length=5000)
    save_for_future: bool = False   # opt-in: HR must tick "save for future questions"


class AnswerBatch(BaseModel):
    answers: list[AnswerItem]


@router.post("/inbox/answer")
def answer_questions(body: AnswerBatch, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    """Only the answers HR actually filled in are sent; everything else stays in the inbox."""
    ai = get_ai()
    answered, saved = 0, 0
    for item in body.answers:
        text = item.answer.strip()
        if not text:
            continue
        qs = list(db.execute(select(Question).where(
            Question.id.in_(item.question_ids), Question.company_id == user.company_id)).scalars())
        if len(qs) != len(set(item.question_ids)):
            # A question id from another company (or a typo) - reject the whole request.
            db.rollback()
            raise HTTPException(404, "One or more questions were not found")
        saved_answer = None
        if item.save_for_future:
            vec, model = _answer_vector(ai, qs)
            saved_answer = SavedAnswer(company_id=user.company_id, question_text=qs[0].text, answer=text,
                                       embedding=vec, embed_model=model, created_by_id=user.id)
            db.add(saved_answer)
            db.flush()
            saved += 1
        for q in qs:
            if q.status != "pending_hr":
                continue
            q.status, q.answer, q.answered_by_id, q.answered_at = "answered_hr", text, user.id, utcnow()
            q.engine = "hr"
            q.sources = [{"type": "hr_answer", "label": f"HR answer, {utcnow():%d %b %Y}",
                          "saved_answer_id": saved_answer.id if saved_answer else None}]
            q.saved_answer_id = saved_answer.id if saved_answer else None
            notify(db, q.asker_id, user.company_id, "hr_answer", "HR answered your question",
                   f"Q: {q.text}\nA: {text}", link="/my-questions")
            answered += 1
    db.commit()
    return {"answered": answered, "saved_for_future": saved}


def _answer_vector(ai, qs: list[Question]):
    """Vector for a saved answer: the average of the questions' vectors from the main model.
    If none has one (asked while Gemini was unavailable), embed the text now - or, if Gemini is
    still unavailable, store the offline vector; lookups handle both."""
    main = [q.embedding for q in qs if q.embed_model == ai.embed_model]
    if main:
        return mean_vector(main), ai.embed_model
    try:
        return ai.embed([qs[0].text], kind="query")[0], ai.embed_model
    except AIUnavailable:
        off = offline_ai()
        return off.embed([qs[0].text], kind="query")[0], off.embed_model


# ------------------------------------------------------ saved answers (cache)
def saved_out(s: SavedAnswer) -> dict:
    return {"id": s.id, "question_text": s.question_text, "answer": s.answer, "created_at": s.created_at.isoformat(),
            "is_active": s.is_active, "needs_review": s.needs_review, "review_reason": s.review_reason,
            "times_used": s.times_used}


@router.get("/saved-answers")
def saved_answers(user: User = Depends(require_hr), db: Session = Depends(get_db)):
    rows = db.execute(select(SavedAnswer).where(SavedAnswer.company_id == user.company_id, SavedAnswer.is_active.is_(True))
                      .order_by(SavedAnswer.needs_review.desc(), SavedAnswer.created_at.desc())).scalars()
    return [saved_out(s) for s in rows]


class SavedPatch(BaseModel):
    answer: str | None = Field(default=None, max_length=5000)
    mark_reviewed: bool = False


def _saved(db: Session, user: User, sid: int) -> SavedAnswer:
    s = db.get(SavedAnswer, sid)
    if s is None or s.company_id != user.company_id or not s.is_active:
        raise HTTPException(404, "Saved answer not found")
    return s


@router.patch("/saved-answers/{sid}")
def update_saved(sid: int, body: SavedPatch, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    s = _saved(db, user, sid)
    if body.answer:
        s.answer = body.answer.strip()
    if body.answer or body.mark_reviewed:  # edited or confirmed -> trusted again
        s.needs_review, s.review_reason = False, None
    db.commit()
    return saved_out(s)


@router.delete("/saved-answers/{sid}")
def delete_saved(sid: int, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    s = _saved(db, user, sid)
    s.is_active = False
    db.commit()
    return {"ok": True}
