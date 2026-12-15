"""Everything that happens when HR uploads a document (or a new version):

1. read the file -> text pieces with page/section       (parsing.py)
2. cut into passages and embed them                     (ai.py)
3. if it is a new version: retire the old one, write a "what changed"
   summary and tell employees                           (changes.py)
4. look for contradictions with the company's other documents
5. flag saved HR answers on the same topic for re-checking (stale cache)
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Chunk, Contradiction, Document, DocumentVersion, SavedAnswer, User, utcnow
from .ai import cosine, get_ai, offline_ai
from .changes import diff_versions
from .notify import notify_roles
from .parsing import chunk_segments, parse_file
from .retrieval import search_chunks




@dataclass
class IngestResult:
    document: Document
    version: DocumentVersion
    chunk_count: int
    change_summary: str | None = None
    contradictions: list[Contradiction] = field(default_factory=list)
    stale_answers: list[SavedAnswer] = field(default_factory=list)


def _embed_text(title: str, section: str | None, text: str) -> str:
    # Putting the title/section in front helps search: "Leave Policy > Earned Leave: ..."
    head = f"{title} > {section}" if section else title
    return f"{head}: {text}"


def retire_version(db: Session, version: DocumentVersion) -> None:
    """A version stops being used: it can no longer answer or contradict anything."""
    version.is_current = False
    for c in db.execute(select(Contradiction).where(
            Contradiction.status == "open",
            or_(Contradiction.version_a_id == version.id, Contradiction.version_b_id == version.id))).scalars():
        c.status = "obsolete"
        c.resolved_at = utcnow()


def ingest_document(db: Session, user: User, data: bytes, filename: str, title: str,
                    audience: str | None = "everyone", document_id: int | None = None) -> IngestResult:
    ai = get_ai()
    segments = parse_file(data, filename)
    pieces = chunk_segments(segments)
    full_text = "\n\n".join(s.text if not s.section else f"# {s.section}\n{s.text}" for s in segments)
    pages = [s.page for s in segments if s.page]

    old_version: DocumentVersion | None = None
    if document_id is not None:
        doc = db.execute(select(Document).where(
            Document.id == document_id, Document.company_id == user.company_id)).scalar_one_or_none()
        if doc is None or doc.is_archived:
            raise LookupError("Document not found")
        old_version = db.execute(select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.is_current.is_(True))).scalar_one_or_none()
        version_no = (old_version.version_no + 1) if old_version else len(doc.versions) + 1
        if title:
            doc.title = title
        if audience:
            doc.audience = audience
        doc.updated_at = utcnow()
    else:
        doc = Document(company_id=user.company_id, title=title, audience=audience or "everyone",
                       created_by_id=user.id)
        db.add(doc)
        db.flush()
        version_no = 1

    version = DocumentVersion(
        company_id=user.company_id, document_id=doc.id, version_no=version_no, filename=filename,
        full_text=full_text, page_count=max(pages) if pages else None, is_current=True,
        uploaded_by_id=user.id, content_sha=hashlib.sha256(full_text.encode("utf-8")).hexdigest(),
    )
    db.add(version)
    db.flush()

    texts = [_embed_text(doc.title, p.section, p.text) for p in pieces]
    vectors = ai.embed(texts, kind="document")   # raises AIUnavailable if Gemini cannot embed now
    new_chunks = []
    for i, (p, v) in enumerate(zip(pieces, vectors)):
        ch = Chunk(company_id=user.company_id, document_id=doc.id, version_id=version.id, chunk_index=i,
                   text=p.text, page=p.page, section=p.section, embedding=v, embed_model=ai.embed_model)
        db.add(ch)
        new_chunks.append(ch)
    off = offline_ai()
    if off.embed_model != ai.embed_model:
        # Backup index: the same passages embedded by the free offline engine, so search keeps
        # working on a day when Gemini embeddings are unavailable.
        for i, (p, v) in enumerate(zip(pieces, off.embed(texts, kind="document"))):
            db.add(Chunk(company_id=user.company_id, document_id=doc.id, version_id=version.id, chunk_index=i,
                         text=p.text, page=p.page, section=p.section, embedding=v, embed_model=off.embed_model))

    result = IngestResult(document=doc, version=version, chunk_count=len(new_chunks))
    who = ("owner", "hr", "employee") if doc.audience == "everyone" else ("owner", "hr")

    if old_version is not None:
        old_chunks = list(db.execute(select(Chunk).where(
            Chunk.version_id == old_version.id, Chunk.embed_model == ai.embed_model)).scalars())
        retire_version(db, old_version)
        changes = diff_versions(old_version.full_text, full_text)
        version.change_summary = ai.summarize_changes(doc.title, changes)
        result.change_summary = version.change_summary
        notify_roles(db, user.company_id, who, "policy_update",
                     f"\"{doc.title}\" was updated (version {version_no})",
                     version.change_summary, link="/updates")
        # passages that actually changed (new text not in old, old text not in new)
        old_texts = {c.text for c in old_chunks}
        new_texts = {c.text for c in new_chunks}
        changed_vecs = [c.embedding for c in new_chunks if c.text not in old_texts] + \
                       [c.embedding for c in old_chunks if c.text not in new_texts]
    else:
        notify_roles(db, user.company_id, who, "policy_update", f"New document: \"{doc.title}\"",
                     "A new policy document is available. You can now ask questions about it.",
                     link="/updates", exclude_user_id=user.id)
        changed_vecs = [c.embedding for c in new_chunks]

    db.flush()
    result.contradictions = detect_contradictions(db, version, doc, new_chunks)
    result.stale_answers = flag_stale_answers(db, user.company_id, doc, version, changed_vecs)
    return result


OFFLINE_CONFLICT_CHECKS = 40


def detect_contradictions(db: Session, version: DocumentVersion, doc: Document,
                          new_chunks: list[Chunk]) -> list[Contradiction]:
    ai = get_ai()
    candidates = []
    for ch in new_chunks:
        for hit in search_chunks(db, version.company_id, "hr", ch.embedding, k=3, exclude_document_id=doc.id):
            if hit.score >= ai.thresholds.contradiction_min:
                candidates.append((hit.score, ch, hit))
    candidates.sort(key=lambda t: t[0], reverse=True)

    # CONTRADICTION_CHECKS limits paid Gemini requests per upload. The offline checker is free,
    # so it looks at many more candidate pairs (a low limit there missed real contradictions).
    uses_gemini = bool(getattr(ai, "_extras_ok", lambda: False)())
    limit = settings.contradiction_checks if uses_gemini else OFFLINE_CONFLICT_CHECKS

    found: list[Contradiction] = []
    seen: set[tuple[int, int]] = set()
    for _, ch, hit in candidates[:limit]:
        if (ch.id, hit.chunk.id) in seen:
            continue
        seen.add((ch.id, hit.chunk.id))
        r = ai.check_conflict(ch.text, hit.chunk.text, doc.title, hit.document.title)
        if not r.conflict:
            continue
        if any(f.version_b_id == hit.version.id and f.excerpt_b == r.excerpt_b for f in found):
            continue
        c = Contradiction(company_id=version.company_id, version_a_id=version.id, version_b_id=hit.version.id,
                          excerpt_a=r.excerpt_a, excerpt_b=r.excerpt_b, explanation=r.explanation)
        db.add(c)
        found.append(c)
    if found:
        notify_roles(db, version.company_id, ("owner", "hr"), "contradiction",
                     f"{len(found)} possible contradiction(s) found after uploading \"{doc.title}\"",
                     found[0].explanation, link="/contradictions")
    db.flush()
    return found


def flag_stale_answers(db: Session, company_id: int, doc: Document, version: DocumentVersion,
                       changed_vecs: list) -> list[SavedAnswer]:
    ai = get_ai()
    if not changed_vecs:
        return []
    flagged = []
    for sa in db.execute(select(SavedAnswer).where(
            SavedAnswer.company_id == company_id, SavedAnswer.is_active.is_(True),
            SavedAnswer.needs_review.is_(False), SavedAnswer.embed_model == ai.embed_model)).scalars():
        best = max(cosine(sa.embedding, v) for v in changed_vecs)
        if best >= ai.thresholds.stale_min:
            sa.needs_review = True
            sa.review_reason = (f"\"{doc.title}\" changed on {version.uploaded_at:%d %b %Y} "
                                f"(version {version.version_no}). Please check this answer is still correct.")
            flagged.append(sa)
    if flagged:
        notify_roles(db, company_id, ("owner", "hr"), "stale_answer",
                     f"{len(flagged)} saved answer(s) need a re-check",
                     f"\"{doc.title}\" changed and may affect answers you saved earlier.", link="/saved-answers")
    return flagged


def backfill_index(db: Session) -> int:
    """Make sure every current document version is searchable with the AI that is running now.

    Example: the database was seeded in offline mode and the app now starts with a Gemini key.
    The passages are re-embedded from their stored text (batched: ~1 request per 100 passages).
    Also restores the offline backup index if it is missing. Returns passages added."""
    ai, off = get_ai(), offline_ai()
    models = [ai] + ([off] if off.embed_model != ai.embed_model else [])
    versions = db.execute(select(DocumentVersion).where(DocumentVersion.is_current.is_(True))).scalars().all()
    added = 0
    for provider in models:
        todo = []
        for v in versions:
            have = db.execute(select(Chunk.id).where(Chunk.version_id == v.id,
                                                     Chunk.embed_model == provider.embed_model).limit(1)).first()
            if have:
                continue
            src = db.execute(select(Chunk).where(Chunk.version_id == v.id).order_by(Chunk.id)).scalars().all()
            seen, pieces = set(), []
            for c in src:  # one copy of each passage (the source rows may hold several indexes)
                if c.chunk_index not in seen:
                    seen.add(c.chunk_index)
                    pieces.append(c)
            if pieces:
                todo.append((v, pieces))
        if not todo:
            continue
        titles = {v.id: db.get(Document, v.document_id).title for v, _ in todo}
        flat = [(v, c) for v, pieces in todo for c in pieces]
        try:
            vectors = provider.embed([_embed_text(titles[v.id], c.section, c.text) for v, c in flat], kind="document")
        except Exception as exc:  # AI unavailable: try again at the next start
            import logging

            logging.getLogger("policypilot").warning("Could not build the %s index now: %s", provider.embed_model, exc)
            continue
        for (v, c), vec in zip(flat, vectors):
            db.add(Chunk(company_id=c.company_id, document_id=c.document_id, version_id=v.id,
                         chunk_index=c.chunk_index, text=c.text, page=c.page, section=c.section,
                         embedding=vec, embed_model=provider.embed_model))
            added += 1
    db.commit()
    return added
