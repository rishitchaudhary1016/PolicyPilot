"""In-app notifications (the bell icon)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Notification, User


def notify(db: Session, user: User | int, company_id: int, kind: str, title: str,
           body: str = "", link: str | None = None) -> None:
    user_id = user if isinstance(user, int) else user.id
    db.add(Notification(company_id=company_id, user_id=user_id, kind=kind,
                        title=title[:300], body=body, link=link))


def users_with_roles(db: Session, company_id: int, roles: tuple[str, ...]) -> list[User]:
    return list(db.execute(
        select(User).where(User.company_id == company_id, User.role.in_(roles), User.is_active.is_(True))
    ).scalars())


def notify_roles(db: Session, company_id: int, roles: tuple[str, ...], kind: str, title: str,
                 body: str = "", link: str | None = None, exclude_user_id: int | None = None) -> None:
    for u in users_with_roles(db, company_id, roles):
        if u.id != exclude_user_id:
            notify(db, u, company_id, kind, title, body, link)
