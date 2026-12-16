"""Vector search: "find the passages most similar to this question".

Three filters are ALWAYS applied, in the database query itself:
  1. company_id = the asker's company      -> no cross-company leaks
  2. only the current version of documents -> never answer from old versions
  3. employees never see hr_only documents -> document access control

On PostgreSQL the similarity ranking runs inside the database with pgvector's
`<=>` (cosine distance) operator. On SQLite we fetch the (already filtered)
rows and rank them with numpy. We use exact search (no approximate index):
with one company's documents it is fast, and it can never "miss" rows the way
an approximate index combined with a company filter can.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sqlalchemy import Float, select
from sqlalchemy.orm import Session

from ..models import Chunk, Document, DocumentVersion, SavedAnswer
from .ai import cosine, get_ai, offline_ai


@dataclass
class Hit:
    chunk: Chunk
    document: Document
    version: DocumentVersion
    score: float  # cosine similarity, higher = more similar

    def as_passage(self) -> dict:
        return {
            "text": self.chunk.text,
            "title": self.document.title,
            "version_no": self.version.version_no,
            "page": self.chunk.page,
            "section": self.chunk.section,
        }


def allowed_audiences(role: str) -> tuple[str, ...]:
    return ("everyone", "hr_only") if role in ("owner", "hr") else ("everyone",)


def search_chunks(db: Session, company_id: int, role: str, qvec, k: int = 6,
                  exclude_document_id: int | None = None, provider=None) -> list[Hit]:
    """`provider` picks the index: normally the main AI's; the offline engine's index is the
    backup used when Gemini embeddings are unavailable (every passage is stored in both)."""
    ai = provider or get_ai()
    stmt = (
        select(Chunk, Document, DocumentVersion)
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.company_id == company_id,
            Document.company_id == company_id,
            DocumentVersion.is_current.is_(True),
            Document.is_archived.is_(False),
            Document.audience.in_(allowed_audiences(role)),
            Chunk.embed_model == ai.embed_model,
        )
    )
    if exclude_document_id is not None:
        stmt = stmt.where(Chunk.document_id != exclude_document_id)

    if db.get_bind().dialect.name == "postgresql":
        dist = Chunk.embedding.op("<=>", return_type=Float)(list(map(float, qvec)))
        rows = db.execute(stmt.add_columns(dist.label("dist")).order_by(dist).limit(k)).all()
        hits = [Hit(c, d, v, 1.0 - float(dd)) for c, d, v, dd in rows]
    else:
        rows = db.execute(stmt).all()
        hits = [Hit(c, d, v, cosine(c.embedding, qvec)) for c, d, v in rows]
        hits.sort(key=lambda h: h.score, reverse=True)
        hits = hits[:k]

    # Belt and braces: even if a query above were ever written wrongly, refuse to
    # return anything from another company.
    return [h for h in hits if h.chunk.company_id == company_id and h.document.company_id == company_id]


def find_saved_answer(db: Session, company_id: int, qvec, provider=None,
                      question_text: str | None = None) -> tuple[SavedAnswer | None, float]:
    """Best reusable HR answer for this question (active, not waiting for re-check).

    Saved answers embedded with the same model are compared directly. Any others (saved while
    Gemini was unavailable, or looked up while it is) are compared with the free offline
    embedding of both texts, against the offline threshold."""
    ai = provider or get_ai()
    rows = db.execute(
        select(SavedAnswer).where(
            SavedAnswer.company_id == company_id,
            SavedAnswer.is_active.is_(True),
            SavedAnswer.needs_review.is_(False),
        )
    ).scalars().all()
    best, best_score = None, 0.0
    off, off_q = offline_ai(), None
    off_best, off_score = None, 0.0
    for sa in rows:
        if sa.embed_model == ai.embed_model:
            s = cosine(sa.embedding, qvec)
            if s > best_score:
                best, best_score = sa, s
        elif question_text:
            if off_q is None:
                off_q = off.embed([question_text], kind="query")[0]
            s = cosine(off.embed([sa.question_text])[0], off_q)
            if s > off_score:
                off_best, off_score = sa, s
    if best is not None and best_score >= ai.thresholds.cache_min:
        return best, best_score
    if off_best is not None and off_score >= off.thresholds.cache_min:
        return off_best, off_score
    return None, best_score


def mean_vector(vectors) -> np.ndarray:
    m = np.mean(np.stack([np.asarray(v, dtype=np.float32) for v in vectors]), axis=0)
    n = np.linalg.norm(m)
    return m / n if n else m


def index_ready(db: Session, company_id: int, embed_model: str) -> bool:
    """True when every current document version of the company has passages embedded with
    `embed_model`. False e.g. right after setup, before the Gemini index has been built."""
    from sqlalchemy import exists

    missing = db.execute(
        select(DocumentVersion.id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(Document.company_id == company_id, DocumentVersion.is_current.is_(True),
               ~exists().where(Chunk.version_id == DocumentVersion.id, Chunk.embed_model == embed_model))
        .limit(1)).first()
    return missing is None
