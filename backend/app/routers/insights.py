"""HR insights: contradictions, missing-answers report, overview numbers; and notifications."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_hr
from ..models import Contradiction, Document, DocumentVersion, Notification, Question, SavedAnswer, User, utcnow
from ..services.ai import get_ai
from ..services.grouping import group_questions

router = APIRouter(prefix="/api", tags=["insights"])


# ------------------------------------------------------------ contradictions
def _ver_label(db: Session, v: DocumentVersion) -> dict:
    d = db.get(Document, v.document_id)
    return {"document_id": d.id, "title": d.title, "version_no": v.version_no, "is_current": v.is_current}


@router.get("/contradictions")
def contradictions(status: str = "open", user: User = Depends(require_hr), db: Session = Depends(get_db)):
    stmt = select(Contradiction).where(Contradiction.company_id == user.company_id)
    if status != "all":
        stmt = stmt.where(Contradiction.status == status)
    rows = db.execute(stmt.order_by(Contradiction.created_at.desc())).scalars()
    return [{"id": c.id, "status": c.status, "explanation": c.explanation, "created_at": c.created_at.isoformat(),
             "a": {**_ver_label(db, c.version_a), "excerpt": c.excerpt_a},
             "b": {**_ver_label(db, c.version_b), "excerpt": c.excerpt_b}} for c in rows]


@router.post("/contradictions/{cid}/resolve")
def resolve_contradiction(cid: int, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    c = db.get(Contradiction, cid)
    if c is None or c.company_id != user.company_id:
        raise HTTPException(404, "Not found")
    c.status, c.resolved_at = "resolved", utcnow()
    db.commit()
    return {"ok": True}


# --------------------------------------------------- missing-answers report
@router.get("/reports/missing")
def missing_report(user: User = Depends(require_hr), db: Session = Depends(get_db)):
    """Questions the documents could not answer, grouped into topics, biggest first."""
    qs = list(db.execute(select(Question).where(
        Question.company_id == user.company_id,
        Question.status.in_(("pending_hr", "answered_hr")))).scalars())
    groups = group_questions(qs)
    ai = get_ai()
    groups.sort(key=lambda g: len({q.asker_id for q in g.items}), reverse=True)
    topics = []
    for i, g in enumerate(groups):
        askers = len({q.asker_id for q in g.items})
        texts = [q.text for q in g.items]
        # AI labels only for real groups (2+ questions); a single question is its own label
        label = ai.topic_label(texts) if i < 15 and len(texts) > 1 else min(texts, key=len)
        pending = sum(1 for q in g.items if q.status == "pending_hr")
        topics.append({
            "topic": label,
            "employees": askers,
            "questions": len(g.items),
            "pending": pending,
            "answered_by_hr": len(g.items) - pending,
            "examples": texts[:5],
            "last_asked": max(q.created_at for q in g.items).isoformat(),
            "summary": f"{askers} employee{'s' if askers != 1 else ''} asked about \"{label}\" "
                       f"- not covered in your documents.",
        })
    return {"total_questions": len(qs), "topics": topics}


@router.get("/reports/overview")
def overview(user: User = Depends(require_hr), db: Session = Depends(get_db)):
    cid = user.company_id
    counts = dict(db.execute(select(Question.status, func.count()).where(Question.company_id == cid)
                             .group_by(Question.status)).all())
    total = sum(counts.values())
    return {
        "questions_total": total,
        "answered_docs": counts.get("answered_docs", 0),
        "answered_cache": counts.get("answered_cache", 0),
        "answered_hr": counts.get("answered_hr", 0),
        "pending_hr": counts.get("pending_hr", 0),
        "documents": db.scalar(select(func.count()).select_from(Document).where(
            Document.company_id == cid, Document.is_archived.is_(False))),
        "open_contradictions": db.scalar(select(func.count()).select_from(Contradiction).where(
            Contradiction.company_id == cid, Contradiction.status == "open")),
        "answers_needing_review": db.scalar(select(func.count()).select_from(SavedAnswer).where(
            SavedAnswer.company_id == cid, SavedAnswer.is_active.is_(True), SavedAnswer.needs_review.is_(True))),
        "members": db.scalar(select(func.count()).select_from(User).where(User.company_id == cid, User.is_active.is_(True))),
    }


# ------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Notification).where(Notification.user_id == user.id, Notification.company_id == user.company_id)
                      .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(50)).scalars()
    items = [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link, "is_read": n.is_read,
              "created_at": n.created_at.isoformat()} for n in rows]
    return {"unread": sum(1 for i in items if not i["is_read"]), "items": items}


class ReadIn(BaseModel):
    ids: list[int] | None = None  # None = mark all as read


@router.post("/notifications/read")
def mark_read(body: ReadIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
    if body.ids:
        stmt = stmt.where(Notification.id.in_(body.ids))
    for n in db.execute(stmt).scalars():
        n.is_read = True
    db.commit()
    return {"ok": True}
