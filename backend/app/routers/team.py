"""Workspace members and invite links."""
from __future__ import annotations

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_hr, require_owner
from ..models import Invite, User, utcnow
from ..security import new_invite_token

router = APIRouter(prefix="/api/team", tags=["team"])


class InviteIn(BaseModel):
    role: Literal["hr", "employee"]
    email: EmailStr | None = None
    expires_days: int = Field(default=7, ge=1, le=60)
    max_uses: int = Field(default=50, ge=1, le=1000)


class RoleIn(BaseModel):
    role: Literal["owner", "hr", "employee"]


def invite_out(i: Invite) -> dict:
    return {"id": i.id, "token": i.token, "role": i.role, "email": i.email, "uses": i.uses,
            "max_uses": i.max_uses, "expires_at": i.expires_at.isoformat(), "revoked": i.revoked,
            "link": f"/join/{i.token}"}


@router.get("/members")
def members(user: User = Depends(require_hr), db: Session = Depends(get_db)):
    rows = db.execute(select(User).where(User.company_id == user.company_id).order_by(User.created_at)).scalars()
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "is_active": u.is_active,
             "created_at": u.created_at.isoformat()} for u in rows]


def _member(db: Session, owner: User, member_id: int) -> User:
    m = db.get(User, member_id)
    if m is None or m.company_id != owner.company_id:
        raise HTTPException(404, "Member not found")
    return m


@router.patch("/members/{member_id}")
def change_role(member_id: int, body: RoleIn, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    m = _member(db, user, member_id)
    if m.id == user.id and body.role != "owner":
        raise HTTPException(400, "You can't remove your own owner role")
    m.role = body.role
    db.commit()
    return {"ok": True}


@router.delete("/members/{member_id}")
def deactivate(member_id: int, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    m = _member(db, user, member_id)
    if m.id == user.id:
        raise HTTPException(400, "You can't remove yourself")
    m.is_active = False
    db.commit()
    return {"ok": True}


@router.post("/invites")
def create_invite(body: InviteIn, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    if body.role == "hr" and user.role != "owner":
        raise HTTPException(403, "Only the owner can invite HR members")
    inv = Invite(company_id=user.company_id, token=new_invite_token(), role=body.role,
                 email=body.email.lower() if body.email else None, created_by_id=user.id,
                 expires_at=utcnow() + timedelta(days=body.expires_days), max_uses=1 if body.email else body.max_uses)
    db.add(inv)
    db.commit()
    return invite_out(inv)


@router.get("/invites")
def list_invites(user: User = Depends(require_hr), db: Session = Depends(get_db)):
    rows = db.execute(select(Invite).where(Invite.company_id == user.company_id)
                      .order_by(Invite.created_at.desc())).scalars()
    return [invite_out(i) for i in rows]


@router.delete("/invites/{invite_id}")
def revoke_invite(invite_id: int, user: User = Depends(require_hr), db: Session = Depends(get_db)):
    inv = db.get(Invite, invite_id)
    if inv is None or inv.company_id != user.company_id:
        raise HTTPException(404, "Invite not found")
    inv.revoked = True
    db.commit()
    return {"ok": True}
