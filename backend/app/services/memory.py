"""Answer memory: reuse an answer Gemini already wrote for the same question on the same documents.

Why: the free Gemini tier allows only a few requests per day. Live-demo visitors mostly click the
same sample questions, so after the first visitor those answers cost nothing.

Safety rules (each one is part of the lookup key, so a stale or foreign answer can never match):
* scope       - the company itself; for the live demo, the template it was copied from.
* who sees    - employees and HR see different documents, so they never share entries.
* fingerprint - hash of every current document's title, audience and exact text. Upload a new
                version, archive a document or change its audience and every old entry stops
                matching automatically.
* model       - entries made with one embedding model are never used with another.
"""
from __future__ import annotations

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AnswerMemory, Company, Document, DocumentVersion
from .retrieval import allowed_audiences

_NON_WORD = re.compile(r"[^a-z0-9]+")


def normalise_question(text: str) -> str:
    return _NON_WORD.sub(" ", text.lower()).strip()


def scope_for(company: Company) -> str:
    if (company.is_sandbox or company.is_template) and company.template_key:
        return f"demo:{company.template_key}"
    return f"company:{company.id}"


def _current_docs(db: Session, company_id: int, role: str):
    return db.execute(
        select(Document, DocumentVersion)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .where(Document.company_id == company_id, Document.is_archived.is_(False),
               Document.audience.in_(allowed_audiences(role)), DocumentVersion.is_current.is_(True))
    ).all()


def corpus_fingerprint(db: Session, company_id: int, role: str) -> str:
    parts = []
    for d, v in _current_docs(db, company_id, role):
        sha = v.content_sha or hashlib.sha256(v.full_text.encode("utf-8")).hexdigest()
        parts.append(f"{d.title}|{d.audience}|{sha}")
    return hashlib.sha256("\n".join(sorted(parts)).encode("utf-8")).hexdigest()


def memory_key(db: Session, company: Company, role: str, text: str, embed_model: str) -> str:
    who = "hr" if "hr_only" in allowed_audiences(role) else "employee"
    raw = "\x1f".join([scope_for(company), who, normalise_question(text),
                       corpus_fingerprint(db, company.id, role), embed_model])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def lookup(db: Session, key: str) -> AnswerMemory | None:
    return db.execute(select(AnswerMemory).where(AnswerMemory.key == key)).scalar_one_or_none()


def store(db: Session, key: str, company: Company, text: str, qvec, embed_model: str,
          found: bool, answer: str, sources: list[dict], engine: str) -> None:
    if lookup(db, key) is not None:
        return
    db.add(AnswerMemory(key=key, scope=scope_for(company), question_text=text, query_embedding=qvec,
                        embed_model=embed_model, found=found, answer=answer or "",
                        sources=[{k: v for k, v in s.items() if k != "document_id"} for s in sources],
                        engine=engine))


def sources_for_company(db: Session, company_id: int, role: str, sources: list[dict]) -> list[dict] | None:
    """Point the remembered citations at this company's own copies of the documents.
    Returns None (= do not use the memory) if any cited document/version is not current here."""
    current = {d.title: (d, v) for d, v in _current_docs(db, company_id, role)}
    out = []
    for s in sources or []:
        hit = current.get(s.get("document_title"))
        if hit is None or hit[1].version_no != s.get("version_no"):
            return None
        out.append({**s, "document_id": hit[0].id})
    return out
