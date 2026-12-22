from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import case, func, select

from app.api.deps import DB, WS
from app.demo.profiles import STORE_PROVIDER
from app.models import (
    AdMetric,
    Application,
    AppLink,
    AppUser,
    DailyAnalytics,
    Integration,
    RevenueRecord,
    SubscriptionSnapshot,
)
from app.periods import Period
from app.plans import free_app_ids
from app.repositories.metrics import Scope, active_providers, demo_providers
from app.schemas import ApplicationCreate, ApplicationOut, ApplicationUpdate
from app.services.analytics import load_revenue, load_subscriptions

router = APIRouter(prefix="/api/applications", tags=["applications"])


LIVE_DATA = (RevenueRecord, SubscriptionSnapshot, AdMetric, DailyAnalytics)


def _live_statuses(db, ws_id: int, app_id: int | None = None) -> dict[int, set[str]]:
    """application id -> statuses of the integrations that feed it.

    An integration feeds an application through its app links and, should a link be missing
    (e.g. lost in a database move), through the live records it stored for that application:
    an app with revenue from a connected store is connected either way.
    """
    status_of = dict(
        db.execute(
            select(Integration.provider, Integration.status).where(Integration.workspace_id == ws_id)
        ).all()
    )
    out: dict[int, set[str]] = {}
    links = (
        select(AppLink.application_id, Integration.status)
        .join(Integration, Integration.id == AppLink.integration_id)
        .where(Integration.workspace_id == ws_id)
    )
    if app_id is not None:
        links = links.where(AppLink.application_id == app_id)
    for a, status in db.execute(links):
        out.setdefault(a, set()).add(status)
    for model in LIVE_DATA:
        stmt = (
            select(model.application_id, model.provider)
            .where(model.workspace_id == ws_id, model.is_demo.is_(False))
            .distinct()
        )
        if app_id is not None:
            stmt = stmt.where(model.application_id == app_id)
        for a, provider in db.execute(stmt):
            if provider in status_of:
                out.setdefault(a, set()).add(status_of[provider])
    return out


def _live_status(statuses: set[str]) -> str:
    if "connected" in statuses:
        return "connected"
    return "error" if "error" in statuses else "not_connected"


def _user_counts(db, ws_id: int, app_id: int | None = None) -> dict[int, tuple[int, int]]:
    """application id -> (users, users active in the last 30 days), from the SDK's app users."""
    since = datetime.now() - timedelta(days=30)
    stmt = (
        select(
            AppUser.application_id,
            func.count(),
            func.sum(case((AppUser.last_seen_at >= since, 1), else_=0)),
        )
        .where(AppUser.workspace_id == ws_id, AppUser.deleted_at.is_(None))
        .group_by(AppUser.application_id)
    )
    if app_id is not None:
        stmt = stmt.where(AppUser.application_id == app_id)
    return {a: (int(n), int(active or 0)) for a, n, active in db.execute(stmt).all()}


def _sdk_apps(db, ws_id: int, app_id: int | None = None) -> set[int]:
    """Applications whose SDK has sent at least one user (deleted users count: the SDK worked)."""
    stmt = select(AppUser.application_id).where(AppUser.workspace_id == ws_id).distinct()
    if app_id is not None:
        stmt = stmt.where(AppUser.application_id == app_id)
    return set(db.scalars(stmt))


STORE_PLATFORM = {"app_store_connect": "ios", "google_play_console": "android"}
PLATFORM_ORDER = ("ios", "android", "web")


def _seen_platforms(db, ws_id: int, app_id: int | None = None) -> dict[int, set[str]]:
    """application id -> platforms its connected stores and SDK users show it runs on."""
    out: dict[int, set[str]] = {}
    links = (
        select(AppLink.application_id, Integration.provider)
        .join(Integration, Integration.id == AppLink.integration_id)
        .where(Integration.workspace_id == ws_id, Integration.status.in_(("connected", "error")))
    )
    sdk = (
        select(AppUser.application_id, AppUser.platform)
        .where(AppUser.workspace_id == ws_id, AppUser.deleted_at.is_(None))
        .group_by(AppUser.application_id, AppUser.platform)
    )
    if app_id is not None:
        links = links.where(AppLink.application_id == app_id)
        sdk = sdk.where(AppUser.application_id == app_id)
    for a, provider in db.execute(links):
        if provider in STORE_PLATFORM:
            out.setdefault(a, set()).add(STORE_PLATFORM[provider])
    for a, platform in db.execute(sdk):
        if platform in PLATFORM_ORDER:
            out.setdefault(a, set()).add(platform)
    return out


def _platforms(app: Application, seen: set[str]) -> list[str]:
    declared = list(app.platforms or [])
    if seen and app.created_by and declared == ["web"]:
        declared = []  # placeholder from a sync that did not know the platform
    extra = [p for p in PLATFORM_ORDER if p in seen and p not in declared]
    return declared + extra


def _to_out(
    db,
    ws,
    app: Application,
    providers: frozenset[str],
    demo: frozenset[str] = frozenset(),
    users: dict[int, tuple[int, int]] | None = None,
    seen: dict[int, set[str]] | None = None,
    sdk: set[int] | None = None,
    live: dict[int, set[str]] | None = None,
    free_apps: frozenset[int] | None = None,
) -> ApplicationOut:
    if app.demo_profile:
        used = {STORE_PROVIDER[s] for s in app.demo_profile.get("stores", {})}
        status = "demo" if used & providers else "not_connected"
    else:
        if live is None:
            live = _live_statuses(db, ws.id, app.id)
        status = _live_status(live.get(app.id, set()))
    if free_apps is None:
        free_apps = free_app_ids(db, ws)
    locked = free_apps is not None and app.id not in free_apps
    p = Period(date.today() - timedelta(days=29), date.today())
    scope = Scope(
        workspace_id=ws.id, providers=providers, app_id=app.id, currency=ws.currency, demo_providers=demo
    )
    revenue = load_revenue(db, scope, p).total.gross if status != "not_connected" and not locked else 0
    subs = 0
    if status != "not_connected" and not locked:
        subs = load_subscriptions(db, scope, Period(p.end, p.end)).active_end
    if users is None:
        users = _user_counts(db, ws.id, app.id)
    total_users, active_users = users.get(app.id, (0, 0))
    if seen is None:
        seen = _seen_platforms(db, ws.id, app.id)
    if sdk is None:
        sdk = _sdk_apps(db, ws.id, app.id)
    return ApplicationOut(
        id=app.id,
        name=app.name,
        icon=app.icon,
        color=app.color,
        platforms=_platforms(app, seen.get(app.id, set())),
        category=app.category,
        bundle_id=app.bundle_id,
        is_demo=app.is_demo,
        created_by=app.created_by,
        connection_status=status,
        revenue_30d_minor=revenue,
        active_subscriptions=subs,
        users=total_users,
        sdk_connected=app.id in sdk,
        admin_connector=bool(app.actions_url and app.actions_secret),
        active_users_30d=active_users,
        locked=locked,
        currency=ws.currency,
        created_at=app.created_at,
    )


def _get(db, ws, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


@router.get("", response_model=list[ApplicationOut])
def list_applications(db: DB, ws: WS):
    providers, demo = active_providers(db, ws.id), demo_providers(db, ws.id)
    apps = db.scalars(select(Application).where(Application.workspace_id == ws.id).order_by(Application.id))
    users = _user_counts(db, ws.id)
    seen = _seen_platforms(db, ws.id)
    sdk = _sdk_apps(db, ws.id)
    live = _live_statuses(db, ws.id)
    free_apps = free_app_ids(db, ws)
    return [_to_out(db, ws, a, providers, demo, users, seen, sdk, live, free_apps) for a in apps]


@router.post("", response_model=ApplicationOut, status_code=201)
def create_application(db: DB, ws: WS, body: ApplicationCreate):
    _ensure_unique_name(db, ws.id, body.name)
    app = Application(workspace_id=ws.id, is_demo=False, demo_profile=None, **body.model_dump())
    db.add(app)
    db.commit()
    db.refresh(app)
    return _to_out(db, ws, app, active_providers(db, ws.id))


@router.get("/{app_id}", response_model=ApplicationOut)
def get_application(db: DB, ws: WS, app_id: int):
    return _to_out(db, ws, _get(db, ws, app_id), active_providers(db, ws.id))


@router.patch("/{app_id}", response_model=ApplicationOut)
def update_application(db: DB, ws: WS, app_id: int, body: ApplicationUpdate):
    app = _get(db, ws, app_id)
    data = body.model_dump(exclude_unset=True)
    if "name" in data:
        data["name"] = data["name"].strip()
        if not data["name"]:
            raise HTTPException(422, "Name must not be blank")
        _ensure_unique_name(db, ws.id, data["name"], exclude_id=app.id)
    if "platforms" in data:
        data["platforms"] = list(dict.fromkeys(data["platforms"]))
    for k, v in data.items():
        setattr(app, k, v)
    db.commit()
    db.refresh(app)
    return _to_out(db, ws, app, active_providers(db, ws.id))


@router.delete("/{app_id}", status_code=204)
def delete_application(db: DB, ws: WS, app_id: int):
    app = _get(db, ws, app_id)
    db.delete(app)  # metric rows cascade via foreign keys
    db.commit()
    return Response(status_code=204)


def _ensure_unique_name(db, ws_id: int, name: str, exclude_id: int | None = None) -> None:
    # Escape LIKE wildcards so a name such as "100%" only matches itself (case-insensitively).
    pattern = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    stmt = select(Application.id).where(
        Application.workspace_id == ws_id, Application.name.ilike(pattern, escape="\\")
    )
    if exclude_id:
        stmt = stmt.where(Application.id != exclude_id)
    if db.scalar(stmt):
        raise HTTPException(409, f'An application named "{name}" already exists.')
