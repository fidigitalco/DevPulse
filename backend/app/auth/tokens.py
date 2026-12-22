"""Single-use links sent by e-mail: password reset and address verification.

Like session tokens, only the SHA-256 hash is stored. A link stops working when it is used, when it
expires, when a newer one of the same kind is sent, or when the account's address changes.
"""

import secrets
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.sessions import hash_token
from app.models import User, UserToken

Kind = Literal["reset", "verify"]
LIFETIME = {"reset": timedelta(hours=1), "verify": timedelta(days=3)}


def create_user_token(db: Session, user: User, kind: Kind, now: datetime | None = None) -> str:
    """Create a token, voiding earlier ones of the same kind. The caller must commit."""
    now = now or datetime.now()
    void_tokens(db, user, kind, now)
    token = secrets.token_urlsafe(32)
    db.add(
        UserToken(
            user_id=user.id,
            kind=kind,
            token_hash=hash_token(token),
            email=user.email,
            created_at=now,
            expires_at=now + LIFETIME[kind],
        )
    )
    return token


def void_tokens(db: Session, user: User, kind: Kind, now: datetime | None = None) -> None:
    db.execute(
        update(UserToken)
        .where(UserToken.user_id == user.id, UserToken.kind == kind, UserToken.used_at.is_(None))
        .values(used_at=now or datetime.now())
    )


def use_user_token(db: Session, token: str, kind: Kind, now: datetime | None = None) -> User | None:
    """The account a valid link belongs to, marking the link used. The caller must commit."""
    now = now or datetime.now()
    row = db.execute(
        select(UserToken, User)
        .join(User, User.id == UserToken.user_id)
        .where(UserToken.token_hash == hash_token(token), UserToken.kind == kind)
    ).first()
    if row is None:
        return None
    link, user = row
    if link.used_at is not None or link.expires_at <= now or link.email != user.email or not user.is_active:
        return None
    # Conditional, so two requests with the same link cannot both succeed.
    claimed = db.execute(
        update(UserToken)
        .where(UserToken.id == link.id, UserToken.used_at.is_(None))
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    return user if claimed == 1 else None
