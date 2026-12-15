"""Live demo: start a private demo copy, switch between its people, see the guided samples."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import get_current_user
from ..models import Company, Document, User
from ..services.ai import get_ai
from ..services.sandbox import active_sandboxes, cleanup_expired, clone_company
from .auth import token_out

router = APIRouter(prefix="/api/demo", tags=["demo"])

_starts: dict[str, deque] = defaultdict(deque)
_starts_lock = threading.Lock()


def _rate_limited(ip: str) -> bool:
    now = time.time()
    with _starts_lock:
        q = _starts[ip]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= settings.sandboxes_per_ip_per_hour:
            return True
        q.append(now)
        return False


def _people(db: Session, company_id: int) -> list[User]:
    order = {"employee": 0, "hr": 1, "owner": 2}
    users = db.execute(select(User).where(User.company_id == company_id)).scalars().all()
    return sorted(users, key=lambda u: (order.get(u.role, 9), u.id))


def ai_status() -> dict:
    ai = get_ai()
    st = ai.status()
    if st is None:
        return {"engine": "offline", "gemini_available": False}
    return {"engine": "gemini", "gemini_available": ai.chat_available("answer"),
            "resets_in_seconds": st["resets_in_seconds"]}


@router.get("/templates")
def templates(db: Session = Depends(get_db)):
    if not settings.demo_enabled:
        return []
    from ..seed import COMPANIES

    specs = {c["key"]: c for c in COMPANIES}
    out = []
    for t in db.execute(select(Company).where(Company.is_template.is_(True)).order_by(Company.id)).scalars():
        spec = specs.get(t.template_key, {})
        docs = db.execute(select(Document).where(Document.company_id == t.id,
                                                 Document.is_archived.is_(False))).scalars().all()
        people = _people(db, t.id)
        out.append({
            "key": t.template_key, "name": t.name, "tagline": spec.get("tagline", ""),
            "documents": len(docs),
            "employee": next((u.name for u in people if u.role == "employee"), None),
            "hr": next((u.name for u in people if u.role == "hr"), None),
        })
    return out


class StartIn(BaseModel):
    template: str


@router.post("/start")
def start(body: StartIn, request: Request, db: Session = Depends(get_db)):
    if not settings.demo_enabled:
        raise HTTPException(404, "The live demo is turned off")
    # Behind one proxy (Render), the LAST address is the one the proxy saw; earlier ones can be faked.
    ip = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (
        request.client.host if request.client else "unknown")
    if _rate_limited(ip):
        raise HTTPException(429, "Too many demos started from your network in the last hour. Please try later.")
    template = db.execute(select(Company).where(Company.is_template.is_(True),
                                                Company.template_key == body.template)).scalar_one_or_none()
    if template is None:
        raise HTTPException(404, "Unknown demo company")
    cleanup_expired(db)
    if active_sandboxes(db) >= settings.max_sandboxes:
        db.commit()
        raise HTTPException(503, "The demo is very busy right now. Please try again in a while.")
    sandbox = clone_company(db, template)
    db.commit()
    employee = next(u for u in _people(db, sandbox.id) if u.role == "employee")
    return token_out(employee)


def _sandbox_of(user: User, db: Session) -> Company:
    company = db.get(Company, user.company_id)
    if company is None or not company.is_sandbox:
        raise HTTPException(404, "Not a demo workspace")
    return company


@router.get("/session")
def session(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    company = _sandbox_of(user, db)
    return {
        "company": company.name,
        "template": company.template_key,
        "expires_at": company.expires_at.isoformat() if company.expires_at else None,
        "people": [{"id": u.id, "name": u.name, "role": u.role} for u in _people(db, company.id)],
        "samples": company.sample_questions or {},
        "ai": ai_status(),
    }


class SwitchIn(BaseModel):
    user_id: int


@router.post("/switch")
def switch(body: SwitchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Become another person of the SAME demo copy (e.g. employee -> HR) without a password.
    Only works inside a sandbox; real workspaces never allow this."""
    company = _sandbox_of(user, db)
    target = db.get(User, body.user_id)
    if target is None or target.company_id != company.id or not target.is_active:
        raise HTTPException(404, "Person not found in this demo")
    return token_out(target)
