"""Password reset and address verification e-mails, sent as background tasks with their own session."""

import logging
import smtplib
from urllib.parse import urlencode

from sqlalchemy import func, select

from app.auth.tokens import Kind, create_user_token
from app.config import get_settings
from app.db import SessionLocal
from app.models import User, UserIdentity
from app.services.notify import _t, send_email

log = logging.getLogger(__name__)
PAGES: dict[str, str] = {"reset": "reset-password", "verify": "verify-email"}


def _send(db, user: User, kind: Kind) -> None:
    token = create_user_token(db, user, kind)
    db.commit()
    # Only ever PUBLIC_URL: the request's Host header can be forged to point the link elsewhere. The
    # token is in the fragment, which browsers send neither to servers nor in the Referer header.
    base = get_settings().public_url.rstrip("/")
    link = f"{base}/{PAGES[kind]}#{urlencode({'token': token})}"
    try:
        send_email(user.email, _t(user, f"{kind}_subject"), _t(user, f"{kind}_body", link=link))
    except (OSError, smtplib.SMTPException) as e:
        log.warning("%s e-mail to user %s failed: %s", kind, user.id, type(e).__name__)


def _can_have_password(db, user: User) -> bool:
    """Not the pre-authentication demo user, which has neither a password nor a Google/Apple account."""
    return user.has_password or bool(
        db.scalar(select(UserIdentity.id).where(UserIdentity.user_id == user.id).limit(1))
    )


def send_password_reset(email: str) -> None:
    if not get_settings().email_links_configured:
        return
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None and user.is_active and _can_have_password(db, user):
            _send(db, user, "reset")


def send_verification(user_id: int) -> None:
    if not get_settings().email_links_configured:
        return
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is not None and user.is_active and user.email_verified_at is None:
            _send(db, user, "verify")
