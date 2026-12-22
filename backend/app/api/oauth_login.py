"""Sign in with Google and Apple: which are available, the way out and the way back.

The way back always ends in a redirect to the web app: signed in, or to /login with a short error code.
"""

import hmac
import logging
import secrets
import time
from datetime import datetime
from typing import Annotated
from urllib.parse import parse_qs, urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import set_session_cookie
from app.api.deps import DB
from app.auth import oauth
from app.auth.sessions import create_session, revoke_user_sessions
from app.auth.tokens import void_tokens
from app.config import get_settings
from app.models import User, UserIdentity
from app.schemas import AuthProvidersOut
from app.security import CredentialDecryptError, decrypt_credentials, encrypt_credentials
from app.services.workspaces import DEFAULT_NOTIFICATION_PREFS, create_workspace_for_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

STATE_COOKIE = "devpulse_oauth"
STATE_PATH = "/api/auth/oauth"
STATE_TTL = 600
MAX_FORM = 32_768


class Refused(Exception):
    """The sign-in cannot continue; ``code`` tells the web app which message to show."""

    def __init__(self, code: str):
        self.code = code


@router.get("/providers", response_model=AuthProvidersOut)
def providers():
    return AuthProvidersOut(google=oauth.enabled("google"), apple=oauth.enabled("apple"))


@router.get("/oauth/{provider}/start", include_in_schema=False)
def start(provider: str):
    if not oauth.enabled(provider):
        raise HTTPException(404, "This way of signing in is not set up on this server.")
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    response = RedirectResponse(oauth.authorize_url(provider, state, nonce, verifier), 303)
    # Ties the answer to this browser, so nobody can be signed in to someone else's account by a link.
    # Apple answers with a cross-site POST, which only carries SameSite=None (and so Secure) cookies.
    apple = provider == "apple"
    response.set_cookie(
        STATE_COOKIE,
        encrypt_credentials(
            {
                "provider": provider,
                "state": state,
                "nonce": nonce,
                "verifier": verifier,
                "exp": int(time.time()) + STATE_TTL,
            }
        ),
        max_age=STATE_TTL,
        path=STATE_PATH,
        httponly=True,
        secure=apple or get_settings().cookie_secure,
        samesite="none" if apple else "lax",
    )
    return response


async def _answer(request: Request) -> dict[str, str]:
    """The provider's answer: the query string from Google, a posted form from Apple."""
    if request.method == "GET":
        return dict(request.query_params)
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_FORM:
            raise HTTPException(413, "Too large")
    return {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}


@router.get("/oauth/{provider}/callback", include_in_schema=False)
@router.post("/oauth/{provider}/callback", include_in_schema=False)
def callback(provider: str, request: Request, db: DB, answer: Annotated[dict, Depends(_answer)]):
    if not oauth.enabled(provider):
        raise HTTPException(404, "This way of signing in is not set up on this server.")
    base = get_settings().public_url.rstrip("/")
    try:
        identity = _identity(provider, request.cookies.get(STATE_COOKIE, ""), answer)
        user, password_removed = _account(db, identity)
        user.last_login_at = datetime.now()
        token = create_session(db, user)
        db.commit()
    except Refused as e:
        db.rollback()
        query = urlencode({"oauth_error": e.code, "provider": provider})
        response = RedirectResponse(f"{base}/login?{query}", 303)
    except IntegrityError:  # the same account signed in twice at once
        db.rollback()
        response = RedirectResponse(f"{base}/login?{urlencode({'oauth_error': 'failed'})}", 303)
    else:
        response = RedirectResponse(
            f"{base}/settings?tab=account&password_removed=1" if password_removed else f"{base}/", 303
        )
        set_session_cookie(response, token)
    response.delete_cookie(STATE_COOKIE, path=STATE_PATH)
    return response


def _identity(provider: str, cookie: str, answer: dict) -> oauth.Identity:
    try:
        saved = decrypt_credentials(cookie)
    except CredentialDecryptError:
        raise Refused("expired") from None
    if saved.get("provider") != provider or saved.get("exp", 0) < time.time():
        raise Refused("expired")
    if not hmac.compare_digest(str(answer.get("state", "")).encode(), saved["state"].encode()):
        raise Refused("expired")
    if answer.get("error") in ("access_denied", "user_cancelled_authorize"):
        raise Refused("cancelled")
    if answer.get("error") or not answer.get("code"):
        log.warning("%s sign-in: %s", provider, str(answer.get("error"))[:60])
        raise Refused("failed")
    try:
        return oauth.fetch_identity(
            provider, answer["code"], saved["nonce"], saved["verifier"], answer.get("user", "")
        )
    except oauth.OAuthError as e:
        log.warning("%s sign-in: %s", provider, e)
        raise Refused("failed") from None


def _account(db: Session, who: oauth.Identity) -> tuple[User, bool]:
    """The account that belongs to this identity, created or linked if needed, and whether its
    password was removed. The caller must commit."""
    now = datetime.now()
    user = db.scalar(
        select(User)
        .join(UserIdentity, UserIdentity.user_id == User.id)
        .where(UserIdentity.provider == who.provider, UserIdentity.subject == who.subject)
    )
    if user is not None:
        if not user.is_active:
            raise Refused("disabled")
        return user, False

    # From here the e-mail address decides, so the provider must vouch for it.
    if not who.email or not who.email_verified:
        raise Refused("unverified")
    password_removed = False
    user = db.scalar(select(User).where(func.lower(User.email) == who.email))
    if user is not None:
        if not user.is_active:
            raise Refused("disabled")
        if user.email_verified_at is None:
            # Whoever chose this password never proved the address is theirs: it may be a stranger who
            # registered it first and waits for the owner. Only the proven owner keeps access.
            password_removed = user.password_hash is not None
            user.password_hash = None
            user.email_verified_at = now
            void_tokens(db, user, "reset")
            void_tokens(db, user, "verify")
            revoke_user_sessions(db, user)
        db.add(UserIdentity(user_id=user.id, provider=who.provider, subject=who.subject, created_at=now))
        return user, password_removed

    cfg = get_settings()
    if not cfg.allow_registration:
        raise Refused("closed")
    user = User(
        name=who.name or who.email.split("@")[0][:120],
        email=who.email,
        theme="dark",
        notification_prefs=dict(DEFAULT_NOTIFICATION_PREFS),
        password_hash=None,
        is_active=True,
        email_verified_at=now,
    )
    db.add(user)
    db.flush()
    db.add(UserIdentity(user_id=user.id, provider=who.provider, subject=who.subject, created_at=now))
    create_workspace_for_user(db, user, seed_demo=cfg.seed_demo_data)  # commits
    return user, False
