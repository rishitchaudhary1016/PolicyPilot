"""Everything that happens when HR uploads a document (or a new version):

1. read the file -> text pieces with page/section       (parsing.py)
2. cut into passages and embed them                     (ai.py)
3. if it is a new version: retire the old one, write a "what changed"
   summary and tell employees                           (changes.py)
4. look for contradictions with the company's other documents
5. flag saved HR answers on the same topic for re-checking (stale cache)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Chunk, Contradiction, Document, DocumentVersion, SavedAnswer, User, utcnow
from .ai import cosine, get_ai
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
        uploaded_by_id=user.id,
    )
    db.add(version)
    db.flush()

    vectors = ai.embed([_embed_text(doc.title, p.section, p.text) for p in pieces], kind="document")
    new_chunks = []
    for i, (p, v) in enumerate(zip(pieces, vectors)):
        ch = Chunk(company_id=user.company_id, document_id=doc.id, version_id=version.id, chunk_index=i,
                   text=p.text, page=p.page, section=p.section, embedding=v, embed_model=ai.embed_model)
        db.add(ch)
        new_chunks.append(ch)

    result = IngestResult(document=doc, version=version, chunk_count=len(new_chunks))
    who = ("owner", "hr", "employee") if doc.audience == "everyone" else ("owner", "hr")

    if old_version is not None:
        old_chunks = list(db.execute(select(Chunk).where(Chunk.version_id == old_version.id)).scalars())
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


def detect_contradictions(db: Session, version: DocumentVersion, doc: Document,
                          new_chunks: list[Chunk]) -> list[Contradiction]:
    ai = get_ai()
    candidates = []
    for ch in new_chunks:
        for hit in search_chunks(db, version.company_id, "hr", ch.embedding, k=3, exclude_document_id=doc.id):
            if hit.score >= ai.thresholds.contradiction_min:
                candidates.append((hit.score, ch, hit))
    candidates.sort(key=lambda t: t[0], reverse=True)

    found: list[Contradiction] = []
    seen: set[tuple[int, int]] = set()
    for _, ch, hit in candidates[:settings.contradiction_checks]:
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
