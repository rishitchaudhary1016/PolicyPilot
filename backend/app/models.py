"""Database tables (SQLAlchemy ORM models).

Golden rule of this file: every table that holds company data has a
`company_id` column. Every query in the app filters on it. That single column
is what keeps Company A from ever seeing Company B's data.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import settings
from .db import Base, Embedding


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


ROLES = ("owner", "hr", "employee")
AUDIENCES = ("everyone", "hr_only")


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Live demo: template companies are copied into private, temporary "sandboxes".
    template_key: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    is_template: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sample_questions: Mapped[list | None] = mapped_column(JSON, nullable=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))  # owner | hr | employee
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    company: Mapped[Company] = relationship()


class Invite(Base):
    __tablename__ = "invites"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(20))  # hr | employee
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)  # optional lock to one email
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    max_uses: Mapped[int] = mapped_column(Integer, default=50)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Document(Base):
    """A logical policy document, e.g. "Leave Policy". Its text lives in versions."""

    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    audience: Mapped[str] = mapped_column(String(20), default="everyone")  # everyone | hr_only
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document", order_by="DocumentVersion.version_no"
    )


class DocumentVersion(Base):
    """One uploaded file. Exactly one version per document is `is_current`;
    only current versions are ever used to answer questions."""

    __tablename__ = "document_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(300))
    full_text: Mapped[str] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)  # "what changed" vs previous
    content_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)  # fingerprint of full_text
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    document: Mapped[Document] = relationship(back_populates="versions")


class Chunk(Base):
    """A passage (a few paragraphs) of a document version + its embedding."""

    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(300), nullable=True)
    embedding = mapped_column(Embedding(settings.embed_dim))
    embed_model: Mapped[str] = mapped_column(String(80))


class SavedAnswer(Base):
    """An HR answer saved for future questions (the "answer cache")."""

    __tablename__ = "saved_answers"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    question_text: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    embedding = mapped_column(Embedding(settings.embed_dim))
    embed_model: Mapped[str] = mapped_column(String(80))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    times_used: Mapped[int] = mapped_column(Integer, default=0)


class Question(Base):
    """Every question an employee asks, and what happened to it.

    status: answered_docs | answered_cache | pending_hr | answered_hr
    """

    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    asker_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    embedding = mapped_column(Embedding(settings.embed_dim))
    embed_model: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), index=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    saved_answer_id: Mapped[int | None] = mapped_column(ForeignKey("saved_answers.id"), nullable=True)
    answered_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # who produced the answer: gemini:<model> | offline | memory | hr_saved | hr
    engine: Mapped[str | None] = mapped_column(String(60), nullable=True)

    asker: Mapped[User] = relationship(foreign_keys=[asker_id])


class Contradiction(Base):
    """Two current documents of the same company that disagree."""

    __tablename__ = "contradictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    version_a_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"))
    version_b_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"))
    excerpt_a: Mapped[str] = mapped_column(Text)
    excerpt_b: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | resolved | obsolete
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    version_a: Mapped[DocumentVersion] = relationship(foreign_keys=[version_a_id])
    version_b: Mapped[DocumentVersion] = relationship(foreign_keys=[version_b_id])


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # hr_answer | policy_update | new_question | contradiction | stale_answer
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AnswerMemory(Base):
    """Answers Gemini already wrote, reused for the SAME question on the SAME documents.

    `key` is a hash of (scope, who may see what, normalised question, fingerprint of the exact
    current documents). Change one word in a document and the fingerprint changes, so an old
    answer can never be served for new documents. Scope is the company itself, or for the live
    demo the template, so visitors' private copies of one demo company share answers - the
    first visitor's question costs one Gemini request, everyone after that costs none.
    """

    __tablename__ = "answer_memory"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    scope: Mapped[str] = mapped_column(String(60), index=True)
    question_text: Mapped[str] = mapped_column(Text)
    query_embedding = mapped_column(Embedding(settings.embed_dim))
    embed_model: Mapped[str] = mapped_column(String(80))
    found: Mapped[bool] = mapped_column(Boolean)
    answer: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    engine: Mapped[str] = mapped_column(String(60))
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
