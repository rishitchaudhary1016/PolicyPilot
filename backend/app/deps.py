"""Reusable request "dependencies": who is calling, and are they allowed?"""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in")
    try:
        payload = decode_token(creds.credentials)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session expired, please log in again")
    user = db.get(User, user_id)
    # Re-read the user from the DB on every request, so a removed user or a
    # changed role takes effect immediately (the token alone is not trusted for that).
    if user is None or not user.is_active or user.company_id != payload.get("cid"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not active")
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have permission to do this")
        return user

    return checker


require_hr = require_roles("owner", "hr")
require_owner = require_roles("owner")
