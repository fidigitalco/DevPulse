"""Admin connector: set up the app's admin API, read a user's profile from it, and act on a user
(block, delete, Pro, notify). Setting it up and acting are for the workspace owner only.
See app.services.app_actions for the protocol the app implements.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import DB, WS, CurrentUser, OwnerMembership
from app.config import get_settings
from app.models import Application, AppUser
from app.plans import PLAN_FEATURES, effective_plan
from app.services import app_actions
from app.services.app_actions import ActionError
from app.services.redact import mask_text

router = APIRouter(prefix="/api", tags=["actions"])


def _app(db, ws_id: int, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws_id:
        raise HTTPException(404, "Application not found")
    if app.is_demo:
        raise HTTPException(409, "Demo applications have no backend to act on.")
    return app


def _state(app: Application, secret: str | None = None) -> dict:
    out = {"url": app.actions_url or "", "configured": app_actions.configured(app)}
    if secret:
        out["secret"] = secret  # shown once, right after it is created
    return out


class ActionsSetup(BaseModel):
    url: Annotated[str, Field(min_length=1, max_length=500)]
    # The app already has a secret (set on its server): use it instead of creating one.
    secret: Annotated[str, Field(min_length=16, max_length=200)] | None = None


@router.get("/applications/{app_id}/actions")
def get_actions(db: DB, owner: OwnerMembership, app_id: int):
    return _state(_app(db, owner.workspace.id, app_id))


@router.put("/applications/{app_id}/actions")
def set_actions(db: DB, owner: OwnerMembership, app_id: int, body: ActionsSetup):
    """Save the connector's base URL. Without a pasted secret, one is created the first time and
    returned once."""
    app = _app(db, owner.workspace.id, app_id)
    try:
        app.actions_url = app_actions.clean_url(body.url)
    except ActionError as e:
        raise HTTPException(e.status, e.message) from e
    secret = None
    if body.secret:
        app_actions.store_secret(app, body.secret.strip())
    elif not app.actions_secret:
        secret = app_actions.new_secret()
        app_actions.store_secret(app, secret)
    db.commit()
    return _state(app, secret)


@router.post("/applications/{app_id}/actions/rotate")
def rotate_actions_secret(db: DB, owner: OwnerMembership, app_id: int):
    """A new secret; the old one stops working at once. Returned once."""
    app = _app(db, owner.workspace.id, app_id)
    secret = app_actions.new_secret()
    app_actions.store_secret(app, secret)
    db.commit()
    return _state(app, secret)


@router.delete("/applications/{app_id}/actions", status_code=204)
def remove_actions(db: DB, owner: OwnerMembership, app_id: int):
    app = _app(db, owner.workspace.id, app_id)
    app.actions_url = None
    app.actions_secret = None
    db.commit()


@router.post("/applications/{app_id}/actions/test")
def test_actions(db: DB, owner: OwnerMembership, user: CurrentUser, app_id: int):
    """Send a signed ``ping`` and report whether the app accepted it."""
    app = _app(db, owner.workspace.id, app_id)
    try:
        answer = app_actions.ping(app)
    except ActionError as e:
        return {"ok": False, "error": e.message}
    return {"ok": True, "app": str(answer.get("app") or ""), "actions": answer.get("actions") or []}


@router.get("/audience/users/{user_id}/app-profile")
def app_profile(db: DB, ws: WS, user_id: int):
    """The account as the app's own admin sees it (counts, sessions, devices, storage…), read
    live from the app's admin connector."""
    if "users" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "The users module is part of the Pro plan.")
    target = db.get(AppUser, user_id)
    if target is None or target.workspace_id != ws.id:
        raise HTTPException(404, "User not found")
    app = db.get(Application, target.application_id)
    if app is None or not app_actions.configured(app) or target.deleted_at is not None:
        return {"available": False}
    try:
        return {"available": True, "profile": app_actions.profile(app, target)}
    except ActionError as e:
        return {"available": True, "error": e.message}


class UserAction(BaseModel):
    action: str
    params: dict[str, Any] = {}


@router.post("/audience/users/{user_id}/actions")
def act_on_user(db: DB, owner: OwnerMembership, user: CurrentUser, user_id: int, body: UserAction):
    """Block, unblock, delete, grant or revoke Pro, or send a notification, through the app."""
    ws = owner.workspace
    if "users" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "The users module is part of the Pro plan.")
    target = db.get(AppUser, user_id)
    if target is None or target.workspace_id != ws.id:
        raise HTTPException(404, "User not found")
    app = _app(db, ws.id, target.application_id)
    try:
        app_actions.perform(db, app, target, body.action, body.params, user.name or user.email)
    except ActionError as e:
        db.rollback()
        raise HTTPException(e.status, e.message) from e
    db.commit()
    return {"ok": True, "deleted": target.deleted_at is not None}


# ------------------------------------------------------------- campaigns through the app
TARGETS = ("all", "premium", "free", "never_pro", "trial", "expiring", "inactive", "user")


def _push_app(db, ws, app_id: int) -> Application:
    if "push" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "The push module is part of the Pro plan.")
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


def _fail(e: ActionError):
    detail = {"message": e.message, "code": e.code} if e.code else e.message
    raise HTTPException(e.status, detail) from e


@router.get("/push/app/{app_id}")
def app_campaigns(db: DB, ws: WS, app_id: int):
    """The app's own notification campaigns, when its admin connector offers them."""
    app = _push_app(db, ws, app_id)
    if not app_actions.configured(app):
        return {"supported": False}
    try:
        data = app_actions.campaigns(app)
    except ActionError as e:
        if e.code == "unsupported":
            return {"supported": False}
        return {
            "supported": True,
            "error": e.message,
            "items": [],
            "targets": {},
            "automatic": [],
            "languages": [],
        }
    return {
        "supported": True,
        "items": data.get("items") or [],
        "targets": data.get("targets") or {},
        "automatic": data.get("automatic") or [],
        "languages": data.get("languages") or [],
    }


class AppCampaignIn(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=100)]
    body: Annotated[str, Field(min_length=1, max_length=500)]
    target: str = "all"
    target_email: Annotated[str, Field(max_length=500)] = ""
    translations: dict[str, dict[str, str]] = {}


@router.post("/push/app/{app_id}/campaigns", status_code=201)
def send_app_campaign(db: DB, ws: WS, app_id: int, body: AppCampaignIn):
    app = _push_app(db, ws, app_id)
    if body.target not in TARGETS:
        raise HTTPException(422, "Unknown audience.")
    try:
        return app_actions.send_campaign(app, body.model_dump())
    except ActionError as e:
        _fail(e)


class TranslateIn(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=100)]
    body: Annotated[str, Field(min_length=1, max_length=500)]


@router.post("/push/app/{app_id}/translate")
def translate_app_campaign(db: DB, ws: WS, app_id: int, body: TranslateIn):
    app = _push_app(db, ws, app_id)
    try:
        return app_actions.translate(app, body.title, body.body)
    except ActionError as e:
        _fail(e)


@router.delete("/push/app/{app_id}/campaigns/{campaign_id}", status_code=204)
def delete_app_campaign(db: DB, ws: WS, app_id: int, campaign_id: int):
    app = _push_app(db, ws, app_id)
    try:
        app_actions.delete_campaign(app, campaign_id)
    except ActionError as e:
        _fail(e)


# -------------------------------------------------------------- feedback through the app
def _feedback_app(db, ws, app_id: int) -> Application:
    if "feedback" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "The feedback module is part of the Pro plan.")
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


@router.get("/feedback/app/{app_id}")
def app_feedback(db: DB, ws: WS, app_id: int, status: str = "", category: str = ""):
    """The app's own feedback (grouped repeats, screenshots), when its connector offers it."""
    app = _feedback_app(db, ws, app_id)
    if not app_actions.configured(app):
        return {"supported": False}
    try:
        data = app_actions.feedback(app, status, category)
    except ActionError as e:
        if e.code == "unsupported":
            return {"supported": False}
        return {"supported": True, "error": e.message, "counts": {}, "items": []}
    return {
        "supported": True,
        "counts": data.get("counts") or {},
        "items": data.get("items") or [],
        "statuses": data.get("statuses") or ["new", "read", "resolved"],
        "categories": data.get("categories") or [],
    }


class FeedbackBulk(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=1000)]
    status: str | None = None


@router.post("/feedback/app/{app_id}/bulk")
def app_feedback_status(db: DB, ws: WS, app_id: int, body: FeedbackBulk):
    app = _feedback_app(db, ws, app_id)
    if not body.status:
        raise HTTPException(422, "Choose a status.")
    try:
        return app_actions.feedback_status(app, body.ids, body.status)
    except ActionError as e:
        _fail(e)


@router.post("/feedback/app/{app_id}/delete")
def app_feedback_delete(db: DB, ws: WS, app_id: int, body: FeedbackBulk):
    app = _feedback_app(db, ws, app_id)
    try:
        return app_actions.feedback_delete(app, body.ids)
    except ActionError as e:
        _fail(e)


def _connector_apps(db, ws) -> list[Application]:
    """Applications whose admin connector may keep their feedback."""
    from sqlalchemy import select

    apps = db.scalars(
        select(Application)
        .where(
            Application.workspace_id == ws.id,
            Application.actions_url.is_not(None),
            Application.is_demo.is_(False),
        )
        .order_by(Application.name)
    )
    return [a for a in apps if app_actions.configured(a)]


@router.get("/feedback/connected")
def connected_feedback(db: DB, ws: WS, status: str = "", category: str = ""):
    """Feedback kept by every app's admin connector, for the "All apps" list: one section per app
    that serves feedback, each group tagged with its application so actions go to the right app."""
    if "feedback" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "The feedback module is part of the Pro plan.")
    out: list[dict] = []
    for app in _connector_apps(db, ws):
        try:
            data = app_actions.feedback(app, status, category)
        except ActionError as e:
            if e.code == "unsupported":
                continue
            out.append({"id": app.id, "name": app.name, "error": e.message, "counts": {}, "items": []})
            continue
        items = [
            {**g, "application_id": app.id, "application": app.name}
            for g in (data.get("items") or [])
            if isinstance(g, dict)
        ]
        out.append(
            {
                "id": app.id,
                "name": app.name,
                "counts": data.get("counts") or {},
                "items": items,
                "categories": data.get("categories") or [],
            }
        )
    return {"apps": out}


@router.get("/feedback/badge")
def feedback_badge(db: DB, ws: WS):
    """Unread feedback for the sidebar: DevPulse's own plus each app connector's "new" count -
    the same numbers the "All apps" Feedback list shows under "New"."""
    if "feedback" not in PLAN_FEATURES[effective_plan(ws)]:
        return {"new": 0, "own": 0, "apps": []}
    from sqlalchemy import func, select

    from app.models import Feedback

    # Only feedback the Feedback page lists: of an application that still exists in this workspace.
    own = db.scalar(
        select(func.count())
        .select_from(Feedback)
        .where(
            Feedback.workspace_id == ws.id,
            Feedback.status == "new",
            Feedback.application_id.in_(select(Application.id).where(Application.workspace_id == ws.id)),
        )
    )
    own = int(own or 0)
    total = own
    per_app: list[dict] = []
    for app in _connector_apps(db, ws):
        try:
            n = int((app_actions.feedback(app, "new").get("counts") or {}).get("new") or 0)
        except (ActionError, ValueError, TypeError):
            continue
        if n:
            total += n
            per_app.append({"id": app.id, "name": app.name, "new": n})
    return {"new": total, "own": own, "apps": per_app}


# ------------------------------------------------------------------- logs from the app
LogLevel = Literal["", "debug", "info", "warning", "error", "critical"]


def _logs_app(db, ws, app_id: int) -> Application:
    if "logs" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "The logs module is part of the Pro plan.")
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


@router.get("/logs/app/{app_id}")
def app_logs(db: DB, ws: WS, app_id: int, level: LogLevel = "", q: str = "", before_id: int | None = None):
    """The log the app keeps on its own server, when its connector offers it, in the shape of
    DevPulse's own log list.

    Like DevPulse's own log, it shows only the last ``LOG_RETENTION_DAYS`` and never a purchase or
    push token in clear, whatever the app's server keeps."""
    app = _logs_app(db, ws, app_id)
    if not app_actions.configured(app):
        return {"supported": False}
    since = datetime.now(UTC) - timedelta(days=get_settings().log_retention_days)
    try:
        data = app_actions.logs(app, level.upper(), q.strip()[:200], before_id, since=since)
    except ActionError as e:
        if e.code == "unsupported":
            return {"supported": False}
        _fail(e)
    rows = [x for x in data.get("items") or [] if isinstance(x, dict)]
    kept = [x for x in rows if not _older_than(x.get("at"), since)]
    return {
        "supported": True,
        "counts": {str(k).lower(): n for k, n in (data.get("counts") or {}).items()},
        # Newest first: once an entry is past retention, every later page is too.
        "has_more": bool(data.get("has_more")) and len(kept) == len(rows),
        "items": [
            {
                "id": x.get("id"),
                "application": app.name,
                "level": str(x.get("level") or "info").lower(),
                "message": mask_text(str(x.get("message") or "")),
                "context": mask_text(str(x.get("endpoint") or "")),
                "data": {},
                "platform": x.get("device") or "",
                "app_version": "",
                "user_id": None,
                "user": x.get("user") or "",
                "email": x.get("email") or "",
                "at": x.get("at"),
            }
            for x in kept
        ],
    }


def _older_than(at: Any, cutoff: datetime) -> bool:
    """Whether the connector's ``at`` (ISO 8601; naive means UTC) is before ``cutoff``. An
    unreadable time is kept rather than hidden."""
    if not isinstance(at, str) or not at:
        return False
    try:
        when = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when < cutoff


@router.delete("/logs/app/{app_id}/{log_id}", status_code=204)
def delete_app_log(db: DB, owner: OwnerMembership, app_id: int, log_id: int):
    app = _logs_app(db, owner.workspace, app_id)
    try:
        app_actions.log_delete(app, log_id)
    except ActionError as e:
        _fail(e)


@router.delete("/logs/app/{app_id}")
def clear_app_logs(db: DB, owner: OwnerMembership, app_id: int, level: LogLevel = ""):
    app = _logs_app(db, owner.workspace, app_id)
    try:
        return {"deleted": int(app_actions.logs_clear(app, level.upper()).get("deleted") or 0)}
    except ActionError as e:
        _fail(e)


# ---------------------------------------------------------------- reports from the app
def _reports_app(db, ws, app_id: int) -> Application:
    if "users" not in PLAN_FEATURES[effective_plan(ws)]:
        raise HTTPException(402, "App reports are part of the Pro plan.")
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


@router.get("/reports/app/{app_id}")
def app_reports(db: DB, ws: WS, app_id: int):
    """The reports the app's admin connector offers (overview, funnel, storage…)."""
    app = _reports_app(db, ws, app_id)
    if not app_actions.configured(app):
        return {"supported": False}
    try:
        return {"supported": True, "reports": app_actions.reports(app)}
    except ActionError as e:
        if e.code == "unsupported":
            return {"supported": False}
        return {"supported": True, "reports": [], "error": e.message}


@router.get("/reports/app/{app_id}/{key}")
def app_report(db: DB, ws: WS, app_id: int, key: str, days: str = "", platform: str = ""):
    app = _reports_app(db, ws, app_id)
    if not key.replace("_", "").isalnum():
        raise HTTPException(404, "Report not found")
    try:
        # tz: the workspace's reporting time zone, so the app cuts "today" and its daily rows at the
        # same midnight as DevPulse's own Users page.
        return app_actions.report(app, key, {"days": days, "platform": platform, "tz": ws.timezone or ""})
    except ActionError as e:
        _fail(e)
