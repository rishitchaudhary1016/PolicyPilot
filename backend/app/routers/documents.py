"""Upload / list / version documents, and the employee "Policy updates" feed."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import get_current_user, require_hr
from ..models import AUDIENCES, Chunk, Document, DocumentVersion, User
from ..services.ai import AIUnavailable, get_ai
from ..services.documents import ingest_document, retire_version
from ..services.parsing import UnsupportedFile
from ..services.retrieval import allowed_audiences

router = APIRouter(prefix="/api", tags=["documents"])


def version_out(v: DocumentVersion) -> dict:
    return {"id": v.id, "version_no": v.version_no, "filename": v.filename, "is_current": v.is_current,
            "uploaded_at": v.uploaded_at.isoformat(), "change_summary": v.change_summary,
            "page_count": v.page_count}


def doc_out(d: Document, with_versions: bool = False) -> dict:
    current = next((v for v in d.versions if v.is_current), None)
    out = {"id": d.id, "title": d.title, "audience": d.audience, "updated_at": d.updated_at.isoformat(),
           "current_version": current.version_no if current else None,
           "version_count": len(d.versions)}
    if with_versions:
        out["versions"] = [version_out(v) for v in reversed(d.versions)]
    return out


def _get_doc(db: Session, user: User, doc_id: int) -> Document:
    d = db.get(Document, doc_id)
    # Another company's document, or an HR-only one for an employee, simply "does not exist".
    if d is None or d.company_id != user.company_id or d.is_archived or d.audience not in allowed_audiences(user.role):
        raise HTTPException(404, "Document not found")
    return d


@router.get("/documents")
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Document).where(
        Document.company_id == user.company_id, Document.is_archived.is_(False),
        Document.audience.in_(allowed_audiences(user.role))).order_by(Document.title)).scalars()
    return [doc_out(d) for d in rows]


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return doc_out(_get_doc(db, user, doc_id), with_versions=True)


@router.get("/documents/{doc_id}/text")
def get_document_text(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = _get_doc(db, user, doc_id)
    cur = next((v for v in d.versions if v.is_current), None)
    return {"title": d.title, "version_no": cur.version_no if cur else None, "text": cur.full_text if cur else ""}


@router.post("/documents")
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(""),
    audience: str | None = Form(None),       # leave empty on a new version to keep the current setting
    document_id: int | None = Form(None),    # set this to upload a NEW VERSION of an existing document
    user: User = Depends(require_hr),
    db: Session = Depends(get_db),
):
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File too large (max {settings.max_upload_mb} MB)")
    if audience in ("", None):
        audience = None if document_id is not None else "everyone"
    elif audience not in AUDIENCES:
        raise HTTPException(400, "Invalid audience")
    filename = file.filename or "document.txt"
    if not title and document_id is None:
        title = filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip().title()
    try:
        res = ingest_document(db, user, data, filename, title.strip(), audience, document_id)
    except UnsupportedFile as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    except LookupError:
        db.rollback()
        raise HTTPException(404, "Document not found")
    except AIUnavailable:
        db.rollback()
        raise HTTPException(503, "The AI service is busy right now (daily limit reached). "
                                 "Please try the upload again later.")
    db.commit()
    db.refresh(res.document)
    return {
        "document": doc_out(res.document),
        "version_no": res.version.version_no,
        "chunks": res.chunk_count,
        "change_summary": res.change_summary,
        "contradictions": [{"id": c.id, "explanation": c.explanation} for c in res.contradictions],
        "stale_answers": len(res.stale_answers),
    }


class DocPatch(BaseModel):
    title: str | None = None
    audience: Literal["everyone", "hr_only"] | None = None


@router.patch("/documents/{doc_id}")
def update_document(doc_id: int, body: DocPatch, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    d = _get_doc(db, user, doc_id)
    if body.title:
        d.title = body.title.strip()
    if body.audience:
        d.audience = body.audience
    db.commit()
    return doc_out(d)


@router.delete("/documents/{doc_id}")
def archive_document(doc_id: int, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    d = _get_doc(db, user, doc_id)
    d.is_archived = True
    for v in d.versions:
        if v.is_current:
            retire_version(db, v)
    db.commit()
    return {"ok": True}


@router.get("/updates")
def policy_updates(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Newest document versions first - with the "what changed" summary for updates."""
    rows = db.execute(
        select(DocumentVersion, Document).join(Document, DocumentVersion.document_id == Document.id)
        .where(Document.company_id == user.company_id, Document.is_archived.is_(False),
               Document.audience.in_(allowed_audiences(user.role)))
        .order_by(DocumentVersion.uploaded_at.desc(), DocumentVersion.id.desc()).limit(50)
    ).all()
    return [{"document_id": d.id, "title": d.title, "version_no": v.version_no, "is_current": v.is_current,
             "uploaded_at": v.uploaded_at.isoformat(), "change_summary": v.change_summary,
             "kind": "updated" if v.version_no > 1 else "new"} for v, d in rows]


@router.get("/documents/{doc_id}/chunks")
def document_chunks(doc_id: int, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    """Debug view for HR: how the current version was split into passages."""
    d = _get_doc(db, user, doc_id)
    cur = next((v for v in d.versions if v.is_current), None)
    rows = db.execute(select(Chunk).where(Chunk.version_id == cur.id, Chunk.embed_model == get_ai().embed_model)
                      .order_by(Chunk.chunk_index)).scalars() if cur else []
    return [{"index": c.chunk_index, "page": c.page, "section": c.section, "text": c.text} for c in rows]
