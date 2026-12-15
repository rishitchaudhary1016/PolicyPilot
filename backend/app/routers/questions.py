"""Employees: ask a question, see My Questions.
HR: the Questions Inbox (grouped), answering, and saved answers (cache)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_hr
from ..models import Question, SavedAnswer, User, utcnow
from ..services.ai import get_ai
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


def question_out(q: Question, include_asker: bool = False) -> dict:
    out = {"id": q.id, "text": q.text, "status": q.status, "status_label": STATUS_LABEL.get(q.status, q.status),
           "answer": q.answer, "sources": q.sources or [], "created_at": q.created_at.isoformat(),
           "answered_at": q.answered_at.isoformat() if q.answered_at else None, "latency_ms": q.latency_ms}
    if include_asker:
        out["asker_name"] = q.asker.name if q.asker else "?"
        out["asker_id"] = q.asker_id
    return out


@router.post("/ask")
def ask(body: AskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    res = ask_question(db, user, body.question)
    return {**question_out(res.question), "message": res.message}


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
    save_for_future: bool = True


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
            vec = mean_vector([q.embedding for q in qs])
            saved_answer = SavedAnswer(company_id=user.company_id, question_text=qs[0].text, answer=text,
                                       embedding=vec, embed_model=ai.embed_model, created_by_id=user.id)
            db.add(saved_answer)
            db.flush()
            saved += 1
        for q in qs:
            if q.status != "pending_hr":
                continue
            q.status, q.answer, q.answered_by_id, q.answered_at = "answered_hr", text, user.id, utcnow()
            q.sources = [{"type": "hr_answer", "label": f"HR answer, {utcnow():%d %b %Y}",
                          "saved_answer_id": saved_answer.id if saved_answer else None}]
            q.saved_answer_id = saved_answer.id if saved_answer else None
            notify(db, q.asker_id, user.company_id, "hr_answer", "HR answered your question",
                   f"Q: {q.text}\nA: {text}", link="/my-questions")
            answered += 1
    db.commit()
    return {"answered": answered, "saved_for_future": saved}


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
