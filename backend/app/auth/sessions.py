"""Opaque session tokens.

The client holds a random token (in an HttpOnly cookie, or as a Bearer token for API
clients). The database stores only its SHA-256 hash, so a database leak does not reveal
usable tokens. A session ends at its absolute expiry, after ``session_idle_days`` without
use, or when it is revoked (sign-out).
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuthSession, User

COOKIE_NAME = "devpulse_session"
COOKIE_PATH = "/api"
# last_used_at is written at most this often, so reads do not turn into writes on every request.
_TOUCH_INTERVAL = timedelta(hours=1)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(db: Session, user: User, now: datetime | None = None) -> str:
    """Create a session and return the raw token. The caller must commit."""
    now = now or datetime.now()
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(days=get_settings().session_ttl_days),
        )
    )
    return token


def resolve_session(db: Session, token: str, now: datetime | None = None) -> tuple[AuthSession, User] | None:
    """Return the live session and its active user for a raw token, or None."""
    if not token or len(token) > 256:
        return None
    now = now or datetime.now()
    row = db.execute(
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(AuthSession.token_hash == hash_token(token))
    ).first()
    if row is None:
        return None
    sess, user = row
    idle_limit = timedelta(days=get_settings().session_idle_days)
    if sess.revoked_at is not None or sess.expires_at <= now or now - sess.last_used_at > idle_limit:
        return None
    if not user.is_active:
        return None
    if now - sess.last_used_at > _TOUCH_INTERVAL:
        sess.last_used_at = now
        db.commit()
    return sess, user


def revoke_user_sessions(db: Session, user: User, keep: AuthSession | None = None) -> None:
    """Sign the user out everywhere (except ``keep``). The caller must commit."""
    stmt = update(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
    if keep is not None:
        stmt = stmt.where(AuthSession.id != keep.id)
    db.execute(stmt.values(revoked_at=datetime.now()))


def revoke_session(db: Session, sess: AuthSession, now: datetime | None = None) -> None:
    sess.revoked_at = sess.revoked_at or (now or datetime.now())
    db.commit()
