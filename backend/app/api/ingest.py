"""Public endpoints the DevPulse SDK calls from inside an app.

Authenticated by the application's ingest key (``X-DevPulse-Key`` header). The key only allows
writing data for its own application, never reading, so it can ship inside the app.
"""

import threading
import time
from collections import deque
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.api.deps import DB
from app.api.links import attribute_from_click, ip_fingerprint
from app.models import AppEvent, Application, AppUser, Feedback, LogEntry, PushDevice
from app.services import activity
from app.services.audience import (
    DELETE_REASONS,
    as_local_naive,
    get_or_create_user,
    local_naive,
    norm_platform,
    record_crash,
)
from app.services.redact import mask_data, mask_text

router = APIRouter(prefix="/api/ingest/v1", tags=["ingest"])

RATE_LIMIT = 600  # requests per application per minute


class _Limiter:
    def __init__(self) -> None:
        self.hits: dict[int, deque[float]] = {}
        self.lock = threading.Lock()

    def allow(self, app_id: int) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits.setdefault(app_id, deque())
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= RATE_LIMIT:
                return False
            q.append(now)
            return True


limiter = _Limiter()


def ingest_app(db: DB, x_devpulse_key: Annotated[str | None, Header()] = None) -> Application:
    if not x_devpulse_key:
        raise HTTPException(401, "Missing X-DevPulse-Key header.")
    app = db.scalar(select(Application).where(Application.ingest_key == x_devpulse_key.strip()))
    if app is None:
        raise HTTPException(401, "Unknown ingest key.")
    if not limiter.allow(app.id):
        raise HTTPException(429, "Too many requests for this application; retry in a minute.")
    return app


IngestApp = Annotated[Application, Depends(ingest_app)]

Str40 = Annotated[str, Field(max_length=40)]
Str120 = Annotated[str, Field(max_length=120)]


class Context(BaseModel):
    """Sent with every call: who and on what. user_id is the app's own id for the user (or an
    anonymous install id)."""

    user_id: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    platform: Str40 = ""
    app_version: Str40 = ""
    device: Str120 = ""


class Premium(BaseModel):
    active: bool
    source: Literal["store", "grant", "trial", ""] = "store"
    until: datetime | None = None


class IdentifyBody(Context):
    user_id: Annotated[str, Field(min_length=1, max_length=128)]
    email: Annotated[str, Field(max_length=255)] | None = None
    name: Annotated[str, Field(max_length=160)] | None = None
    auth_provider: Annotated[str, Field(max_length=32)] | None = None
    country: Annotated[str, Field(max_length=2)] | None = None
    language: Annotated[str, Field(max_length=12)] | None = None
    source: Annotated[str, Field(max_length=64)] | None = None
    campaign: Str120 | None = None
    premium: Premium | None = None
    # The account is blocked in the app (cannot sign in).
    blocked: bool | None = None
    properties: dict | None = None
    # For a backend that sends users it already has: when the account was created and when it was
    # last used. Without them a user counts as new and active on the day DevPulse first hears of it.
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None


class IdentifyBatchBody(BaseModel):
    users: Annotated[list[IdentifyBody], Field(min_length=1, max_length=100)]


class EventIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=64)]
    properties: dict = {}
    ts: datetime | None = None


class EventsBody(Context):
    events: Annotated[list[EventIn], Field(min_length=1, max_length=100)]


class LogIn(BaseModel):
    level: Literal["debug", "info", "warning", "error"] = "info"
    message: Annotated[str, Field(min_length=1, max_length=4000)]
    context: Annotated[str, Field(max_length=200)] = ""
    data: dict = {}
    ts: datetime | None = None


class LogsBody(Context):
    logs: Annotated[list[LogIn], Field(min_length=1, max_length=100)]


class CrashBody(Context):
    message: Annotated[str, Field(min_length=1, max_length=4000)]
    stack_trace: Annotated[str, Field(max_length=32000)] = ""
    ts: datetime | None = None


class FeedbackBody(Context):
    message: Annotated[str, Field(min_length=1, max_length=4000)]
    category: Literal["bug", "idea", "question", "praise", "other"] = "other"
    email: Annotated[str, Field(max_length=255)] = ""
    rating: Annotated[int, Field(ge=1, le=5)] | None = None


class PushTokenBody(Context):
    user_id: Annotated[str, Field(min_length=1, max_length=128)]
    token: Annotated[str, Field(min_length=10, max_length=512)]


class DeleteUserBody(BaseModel):
    user_id: Annotated[str, Field(min_length=1, max_length=128)]
    reason: str = ""
    note: Annotated[str, Field(max_length=500)] = ""
    # Who deleted it: the person themselves (default), an admin, or a merge into another account.
    source: Literal["self", "admin", "merge"] = "self"
    # Where: ios | android | web | page (a delete page) | admin.
    via: Annotated[str, Field(max_length=16)] = ""
    # The admin's name, when source is "admin".
    deleted_by: Annotated[str, Field(max_length=160)] = ""


def _announce_signup(db, app: Application, user: AppUser) -> None:
    """A user created by this request who signed up recently is a new sign-up."""
    if getattr(user, "created_now", False):
        user.created_now = False
        if activity.is_recent_signup(user.first_seen_at, datetime.now()):
            activity.note(db, app.workspace_id, "new_user", app=app)


def _user(db, app: Application, ctx: Context, when: datetime, announce: bool = True) -> AppUser | None:
    if not ctx.user_id:
        return None
    user = get_or_create_user(db, app, ctx.user_id, when)
    if user.deleted_at is not None:
        return None  # a deleted account stays deleted; its data is not reattached
    if announce:
        _announce_signup(db, app, user)
    if ctx.platform:
        user.platform = norm_platform(ctx.platform)
    if ctx.app_version:
        user.app_version = ctx.app_version
    if ctx.device:
        user.device = ctx.device
    return user


def _identify(db, app: Application, body: IdentifyBody, now: datetime) -> AppUser | None:
    """Create or update one user from an identify body. None when the user was deleted."""
    # local_naive also keeps a time sent from the future at now.
    first_seen = local_naive(body.first_seen_at) if body.first_seen_at else None
    last_seen = local_naive(body.last_seen_at) if body.last_seen_at else now
    user = _user(db, app, body, last_seen, announce=False)
    if user is None:
        return None
    if first_seen is not None and first_seen < user.first_seen_at:
        user.first_seen_at = first_seen
    created = getattr(user, "created_now", False)
    was_premium = user.premium
    _announce_signup(db, app, user)  # after first_seen_at: an existing account is not "new"
    if user.last_seen_at < user.first_seen_at:
        user.last_seen_at = user.first_seen_at
    for field in ("email", "name", "auth_provider", "language", "source", "campaign"):
        value = getattr(body, field)
        if value is not None:
            # The first source a user is seen with is kept: it is where they came from.
            if field in ("source", "campaign") and getattr(user, field):
                continue
            setattr(user, field, value.strip())
    if body.country:
        user.country = body.country.upper()
    if body.premium is not None:
        user.premium = body.premium.active
        user.premium_source = body.premium.source if body.premium.active else ""
        if body.premium.active:
            user.ever_premium = True
        # An end date is in the future by nature: converted, never clamped to now.
        user.premium_until = as_local_naive(body.premium.until) if body.premium.until else None
        # Paid Premium that started now; not an existing subscriber DevPulse hears of the first time.
        if (
            body.premium.active
            and body.premium.source == "store"
            and not was_premium
            and (not created or activity.is_recent_signup(user.first_seen_at, now))
        ):
            activity.note(db, app.workspace_id, "new_premium", app=app)
    if body.blocked is not None:
        user.blocked = body.blocked
    if body.properties:
        user.properties = {**(user.properties or {}), **body.properties}
    return user


@router.post("/identify", status_code=202)
def identify(body: IdentifyBody, app: IngestApp, db: DB, request: Request) -> dict:
    now = datetime.now()
    user = _identify(db, app, body, now)
    if user is None:
        return {"ok": False, "reason": "deleted"}
    # Called from the device: a new user without a source may have come from a tracked link.
    attribute_from_click(db, app, user, ip_fingerprint(request), now)
    db.commit()
    return {"ok": True}


@router.post("/identify/batch", status_code=202)
def identify_batch(body: IdentifyBatchBody, app: IngestApp, db: DB) -> dict:
    """Up to 100 users in one request, for a backend sending its users (also the existing ones)."""
    now = datetime.now()
    deleted = sum(_identify(db, app, u, now) is None for u in body.users)
    db.commit()
    return {"accepted": len(body.users) - deleted, "deleted": deleted}


@router.post("/events", status_code=202)
def events(body: EventsBody, app: IngestApp, db: DB) -> dict:
    user = _user(db, app, body, datetime.now())
    for e in body.events:
        if user is not None and e.name == "session_start":
            user.sessions += 1
        db.add(
            AppEvent(
                workspace_id=app.workspace_id,
                application_id=app.id,
                app_user_id=user.id if user else None,
                name=e.name,
                platform=norm_platform(body.platform),
                properties=e.properties,
                occurred_at=local_naive(e.ts),
            )
        )
    db.commit()
    return {"accepted": len(body.events)}


@router.post("/logs", status_code=202)
def logs(body: LogsBody, app: IngestApp, db: DB) -> dict:
    user = _user(db, app, body, datetime.now())
    for entry in body.logs:
        db.add(
            LogEntry(
                workspace_id=app.workspace_id,
                application_id=app.id,
                app_user_id=user.id if user else None,
                level=entry.level,
                # Purchase / push tokens are never stored in clear (app.services.redact).
                message=mask_text(entry.message),
                context=mask_text(entry.context),
                data=mask_data(entry.data),
                platform=norm_platform(body.platform),
                app_version=body.app_version,
                occurred_at=local_naive(entry.ts),
            )
        )
    db.commit()
    return {"accepted": len(body.logs)}


@router.post("/crash", status_code=202)
def crash(body: CrashBody, app: IngestApp, db: DB) -> dict:
    when = local_naive(body.ts)
    user = _user(db, app, body, datetime.now())
    group = record_crash(
        db,
        app,
        user,
        body.message,
        body.stack_trace,
        norm_platform(body.platform),
        body.app_version,
        body.device or (user.device if user else ""),
        when,
    )
    db.commit()
    return {"group": group.id}


@router.post("/feedback", status_code=202)
def feedback(body: FeedbackBody, app: IngestApp, db: DB) -> dict:
    user = _user(db, app, body, datetime.now())
    db.add(
        Feedback(
            workspace_id=app.workspace_id,
            application_id=app.id,
            app_user_id=user.id if user else None,
            email=body.email or (user.email if user else ""),
            category=body.category,
            message=body.message,
            rating=body.rating,
            platform=norm_platform(body.platform),
            app_version=body.app_version,
            created_at=datetime.now(),
        )
    )
    db.commit()
    return {"ok": True}


@router.post("/push-token", status_code=202)
def push_token(body: PushTokenBody, app: IngestApp, db: DB) -> dict:
    now = datetime.now()
    user = _user(db, app, body, now)
    if user is None:
        return {"ok": False, "reason": "deleted"}
    device = db.scalar(
        select(PushDevice).where(PushDevice.application_id == app.id, PushDevice.token == body.token)
    )
    if device is None:
        device = PushDevice(application_id=app.id, token=body.token, app_user_id=user.id)
        db.add(device)
    device.app_user_id = user.id
    device.platform = norm_platform(body.platform) or user.platform
    device.updated_at = now
    db.commit()
    return {"ok": True}


@router.post("/delete-user", status_code=202)
def delete_user(body: DeleteUserBody, app: IngestApp, db: DB) -> dict:
    """The user deleted their account in the app: personal fields are erased, the row stays as a
    counted, anonymous record of the deletion (with the reason, when given)."""
    user = db.scalar(
        select(AppUser).where(AppUser.application_id == app.id, AppUser.external_id == body.user_id)
    )
    if user is None or user.deleted_at is not None:
        return {"ok": True}
    anonymize(db, user, body.reason if body.reason in DELETE_REASONS else "", body.note)
    user.delete_source = body.source
    user.delete_via = body.via
    user.deleted_by = body.deleted_by if body.source == "admin" else ""
    if body.source != "merge":  # a merge is not a lost user
        activity.note(db, app.workspace_id, "deleted_user", app=app)
    db.commit()
    return {"ok": True}


def anonymize(db, user: AppUser, reason: str, note: str) -> None:
    user.deleted_at = datetime.now()
    user.delete_reason = reason
    user.delete_note = note
    user.email = ""
    user.name = ""
    user.device = ""
    user.properties = {}
    # Keep the row unique but unlinkable to the app's id for this person.
    user.external_id = f"deleted:{user.id}"
    db.execute(delete(PushDevice).where(PushDevice.app_user_id == user.id))
