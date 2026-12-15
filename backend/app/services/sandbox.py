"""Live demo sandboxes: every visitor gets a private, temporary copy of a demo company.

Why: if all visitors shared one demo company, the first recruiter who answered the "WFH internet
allowance" question as HR would spoil the demo for everyone after them (the question would no
longer go to HR). A private copy keeps every visit fresh and keeps visitors' data apart.

Copying is pure database work: documents, versions, passages WITH their stored vectors, saved
answers, open questions, contradictions and notifications are copied row by row with new ids.
No file is re-read and no AI request is made, so starting a demo is instant and free.
Sandboxes expire after SANDBOX_HOURS and are deleted the next time someone starts a demo.
"""
from __future__ import annotations

import secrets
from datetime import timedelta

from sqlalchemy import delete, func, inspect, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (Chunk, Company, Contradiction, Document, DocumentVersion, Invite, Notification,
                      Question, SavedAnswer, User, utcnow)
from ..security import hash_password

# Copy order (parents before children) and which columns point at which copied table.
CLONE_PLAN = [
    (User, {}),
    (Document, {"created_by_id": User}),
    (DocumentVersion, {"document_id": Document, "uploaded_by_id": User}),
    (Chunk, {"document_id": Document, "version_id": DocumentVersion}),
    (SavedAnswer, {"created_by_id": User}),
    (Question, {"asker_id": User, "saved_answer_id": SavedAnswer, "answered_by_id": User}),
    (Contradiction, {"version_a_id": DocumentVersion, "version_b_id": DocumentVersion}),
    (Notification, {"user_id": User}),
]
DELETE_ORDER = [Notification, Contradiction, Question, SavedAnswer, Chunk, DocumentVersion, Document, Invite, User]


def _columns(model) -> list[str]:
    return [a.key for a in inspect(model).column_attrs if a.key != "id"]


def clone_company(db: Session, template: Company) -> Company:
    tag = secrets.token_hex(4)
    sandbox = Company(name=template.name, template_key=template.template_key, is_sandbox=True,
                      expires_at=utcnow() + timedelta(hours=settings.sandbox_hours),
                      sample_questions=template.sample_questions)
    db.add(sandbox)
    db.flush()
    unusable_password = hash_password(secrets.token_urlsafe(32))  # demo users never log in by password
    ids: dict = {model: {} for model, _ in CLONE_PLAN}
    for model, fks in CLONE_PLAN:
        cols = _columns(model)
        copies = []
        for row in db.execute(select(model).where(model.company_id == template.id).order_by(model.id)).scalars():
            data = {c: getattr(row, c) for c in cols}
            data["company_id"] = sandbox.id
            for col, target in fks.items():
                if data[col] is not None:
                    data[col] = ids[target][data[col]]
            if model is User:
                local = row.email.split("@")[0]
                data.update(email=f"{local}.{tag}@sandbox.policypilot", password_hash=unusable_password,
                            is_active=True)
            obj = model(**data)
            db.add(obj)
            copies.append((row.id, obj))
        db.flush()
        ids[model] = {old: obj.id for old, obj in copies}
    return sandbox


def delete_companies(db: Session, company_ids: list[int]) -> None:
    if not company_ids:
        return
    for model in DELETE_ORDER:
        db.execute(delete(model).where(model.company_id.in_(company_ids)))
    db.execute(delete(Company).where(Company.id.in_(company_ids)))


def cleanup_expired(db: Session) -> int:
    expired = list(db.execute(select(Company.id).where(
        Company.is_sandbox.is_(True), Company.expires_at < utcnow())).scalars())
    delete_companies(db, expired)
    return len(expired)


def active_sandboxes(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Company).where(Company.is_sandbox.is_(True))) or 0
