"""Sign up (creates a company workspace), log in, join via invite link."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import Company, Invite, User, utcnow
from ..security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignupIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class JoinIn(BaseModel):
    token: str
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
            "company_id": u.company_id, "company_name": u.company.name if u.company else None,
            "is_demo": bool(u.company and u.company.is_sandbox)}


def token_out(u: User) -> dict:
    return {"access_token": create_token(u.id, u.company_id, u.role), "token_type": "bearer", "user": user_out(u)}


def _email_taken(db: Session, email: str) -> bool:
    return db.execute(select(User).where(func.lower(User.email) == email.lower())).scalar_one_or_none() is not None


@router.post("/signup")
def signup(body: SignupIn, db: Session = Depends(get_db)):
    if _email_taken(db, body.email):
        raise HTTPException(409, "An account with this email already exists")
    company = Company(name=body.company_name.strip())
    db.add(company)
    db.flush()
    owner = User(company_id=company.id, email=body.email.lower(), name=body.name.strip(),
                 password_hash=hash_password(body.password), role="owner")
    db.add(owner)
    db.commit()
    db.refresh(owner)
    return token_out(owner)


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(func.lower(User.email) == body.email.lower())).scalar_one_or_none()
    # Same message for "no such user" and "wrong password": don't reveal which emails exist.
    if user is None or not verify_password(body.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Wrong email or password")
    return token_out(user)


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


def _valid_invite(db: Session, token: str) -> Invite:
    inv = db.execute(select(Invite).where(Invite.token == token)).scalar_one_or_none()
    if inv is None or inv.revoked or inv.expires_at < utcnow() or inv.uses >= inv.max_uses:
        raise HTTPException(404, "This invite link is invalid or has expired")
    return inv


@router.get("/invite/{token}")
def invite_info(token: str, db: Session = Depends(get_db)):
    inv = _valid_invite(db, token)
    company = db.get(Company, inv.company_id)
    return {"company_name": company.name, "role": inv.role, "email": inv.email}


@router.post("/join")
def join(body: JoinIn, db: Session = Depends(get_db)):
    inv = _valid_invite(db, body.token)
    if inv.email and inv.email.lower() != body.email.lower():
        raise HTTPException(403, "This invite was created for a different email address")
    if _email_taken(db, body.email):
        raise HTTPException(409, "An account with this email already exists")
    user = User(company_id=inv.company_id, email=body.email.lower(), name=body.name.strip(),
                password_hash=hash_password(body.password), role=inv.role)
    inv.uses += 1
    db.add(user)
    db.commit()
    db.refresh(user)
    return token_out(user)
