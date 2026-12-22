"""Registration, sign-in, sign-out and the current session.

The session token is set as an HttpOnly cookie and is never returned in a response body.
API clients that cannot use cookies send the same token as ``Authorization: Bearer``; they
get it from the ``Set-Cookie`` header of the register or login response.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.api.admin import is_superadmin
from app.api.deps import DB, CurrentSessionDep
from app.auth.passwords import burn_time, hash_password, verify_password
from app.auth.ratelimit import login_limiter, mail_limiter
from app.auth.sessions import (
    COOKIE_NAME,
    COOKIE_PATH,
    create_session,
    revoke_session,
    revoke_user_sessions,
)
from app.auth.tokens import use_user_token, void_tokens
from app.config import get_settings
from app.models import User, Workspace, WorkspaceMember
from app.schemas import (
    AuthOut,
    ChangePasswordIn,
    DeleteAccountIn,
    ForgotPasswordIn,
    LoginIn,
    MembershipOut,
    RegisterIn,
    ResetPasswordIn,
    UserOut,
    VerifyEmailIn,
)
from app.services.account_mail import send_password_reset, send_verification
from app.services.workspaces import DEFAULT_NOTIFICATION_PREFS, create_workspace_for_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS = "Invalid email or password"


def set_session_cookie(response: Response, token: str) -> None:
    cfg = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=cfg.session_ttl_days * 86400,
        path=COOKIE_PATH,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite="lax",
    )


def _clear_cookie(response: Response) -> None:
    cfg = get_settings()
    response.delete_cookie(
        COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=cfg.cookie_secure, samesite="lax"
    )


def _auth_out(db, user: User) -> AuthOut:
    rows = db.execute(
        select(Workspace.id, Workspace.name, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .order_by(WorkspaceMember.id)
    ).all()
    return AuthOut(
        user=UserOut.model_validate(user).model_copy(update={"is_superadmin": is_superadmin(user)}),
        workspaces=[MembershipOut(id=i, name=n, role=r) for i, n, r in rows],
    )


def _client_key(request: Request, email: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{email}|{host}"


@router.post("/register", response_model=AuthOut, status_code=201)
def register(db: DB, body: RegisterIn, response: Response, tasks: BackgroundTasks):
    cfg = get_settings()
    if not cfg.allow_registration:
        raise HTTPException(403, "Registration is disabled.")
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Name must not be blank")
    email = body.email.strip().lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(
        name=name,
        email=email,
        theme="dark",
        notification_prefs=dict(DEFAULT_NOTIFICATION_PREFS),
        password_hash=hash_password(body.password),
        is_active=True,
        last_login_at=datetime.now(),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # two registrations for the same email at once
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.") from None
    create_workspace_for_user(db, user, seed_demo=cfg.seed_demo_data)  # commits
    token = create_session(db, user)
    db.commit()
    set_session_cookie(response, token)
    tasks.add_task(send_verification, user.id)
    return _auth_out(db, user)


@router.post("/login", response_model=AuthOut)
def login(db: DB, body: LoginIn, request: Request, response: Response):
    email = body.email.strip().lower()
    key = _client_key(request, email)
    if login_limiter.is_blocked(key):
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in a few minutes.")
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        burn_time(body.password)
        ok = False
    else:
        ok = verify_password(body.password, user.password_hash) and user.is_active
    if not ok:
        login_limiter.record_failure(key)
        raise HTTPException(401, INVALID_CREDENTIALS)
    login_limiter.reset(key)
    user.last_login_at = datetime.now()
    token = create_session(db, user)
    db.commit()
    set_session_cookie(response, token)
    return _auth_out(db, user)


@router.post("/logout", status_code=204)
def logout(db: DB, current: CurrentSessionDep, response: Response):
    revoke_session(db, current.session)
    _clear_cookie(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=AuthOut)
def me(db: DB, current: CurrentSessionDep):
    return _auth_out(db, current.user)


# ------------------------------------------------------- password and address
INVALID_LINK = "This link is invalid or has expired. Ask for a new one."


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotPasswordIn, request: Request, tasks: BackgroundTasks):
    """Send a reset link. The answer never says whether the address has an account: the lookup and
    the e-mail happen after the response, so its timing does not tell either."""
    if not get_settings().email_links_configured:
        raise HTTPException(409, "This server cannot send e-mail. Ask its administrator for a new password.")
    email = body.email.strip().lower()
    host = request.client.host if request.client else "unknown"
    keys = (f"forgot|{email}", f"forgot-host|{host}")
    if any(mail_limiter.is_blocked(k) for k in keys):
        raise HTTPException(429, "Too many requests. Try again in an hour.")
    for k in keys:
        mail_limiter.record_failure(k)
    tasks.add_task(send_password_reset, email)
    return {"ok": True}


@router.post("/reset-password", status_code=204)
def reset_password(db: DB, body: ResetPasswordIn, response: Response):
    """Set a new password with a link from the e-mail, and sign out every device."""
    user = use_user_token(db, body.token, "reset")
    if user is None:
        db.rollback()
        raise HTTPException(400, INVALID_LINK)
    user.password_hash = hash_password(body.password)
    user.email_verified_at = user.email_verified_at or datetime.now()  # the link reached the address
    revoke_user_sessions(db, user)
    db.commit()
    _clear_cookie(response)
    response.status_code = 204
    return response


@router.post("/verify-email", status_code=204)
def verify_email(db: DB, body: VerifyEmailIn):
    user = use_user_token(db, body.token, "verify")
    if user is None:
        db.rollback()
        raise HTTPException(400, INVALID_LINK)
    user.email_verified_at = datetime.now()
    db.commit()


@router.post("/resend-verification", status_code=202)
def resend_verification(current: CurrentSessionDep, tasks: BackgroundTasks):
    if not get_settings().email_links_configured:
        raise HTTPException(409, "This server cannot send e-mail.")
    if current.user.email_verified_at is not None:
        return {"ok": True}
    key = f"verify|{current.user.id}"
    if mail_limiter.is_blocked(key):
        raise HTTPException(429, "Too many requests. Try again in an hour.")
    mail_limiter.record_failure(key)
    tasks.add_task(send_verification, current.user.id)
    return {"ok": True}


RECENT_SIGN_IN = timedelta(minutes=10)


def _confirm_password(current, password: str) -> None:
    """Changing how an account is opened, or closing it, asks for the password again. An account without
    one (Google or Apple) must have signed in a moment ago."""
    if current.user.password_hash is None:
        if datetime.now() - current.session.created_at > RECENT_SIGN_IN:
            message = "Sign out, sign in again with Google or Apple, and repeat this within 10 minutes."
            raise HTTPException(403, {"message": message, "code": "reauth"})
        return
    key = f"confirm|{current.user.id}"
    if login_limiter.is_blocked(key):
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    if not verify_password(password, current.user.password_hash):
        login_limiter.record_failure(key)
        raise HTTPException(403, "The current password is wrong.")
    login_limiter.reset(key)


@router.post("/change-password", status_code=204)
def change_password(db: DB, current: CurrentSessionDep, body: ChangePasswordIn):
    """Set a new password and sign out every other device."""
    _confirm_password(current, body.current_password)
    current.user.password_hash = hash_password(body.password)
    void_tokens(db, current.user, "reset")
    revoke_user_sessions(db, current.user, keep=current.session)
    db.commit()


@router.post("/delete-account", status_code=204)
def delete_account(db: DB, current: CurrentSessionDep, body: DeleteAccountIn, response: Response):
    """Delete the account, the workspaces it owns and everything in them. Cannot be undone."""
    _confirm_password(current, body.password)
    owned = db.scalars(select(Workspace).where(Workspace.owner_id == current.user.id)).all()
    if any(ws.stripe_subscription_id and ws.plan == "pro" for ws in owned):
        raise HTTPException(409, "Cancel the Pro subscription first, so it is not charged again.")
    for ws in owned:
        db.execute(delete(Workspace).where(Workspace.id == ws.id))  # its rows cascade
    db.execute(delete(User).where(User.id == current.user.id))
    db.commit()
    _clear_cookie(response)
    response.status_code = 204
    return response
