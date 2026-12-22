import contextlib
import secrets
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, WS, CurrentUser, OwnerMembership, token_from_request
from app.auth.sessions import resolve_session
from app.config import get_settings
from app.db import SessionLocal
from app.integrations import REGISTRY, InvalidCredentials, ProviderError, get_adapter
from app.integrations.admob import SCOPE as ADMOB_SCOPE
from app.integrations.admob import first_publisher_id
from app.integrations.google_ads import SCOPE as GOOGLE_ADS_SCOPE
from app.integrations.google_auth import TOKEN_URL
from app.models import (
    Application,
    AppLink,
    DailyAnalytics,
    Integration,
    Notification,
    Workspace,
    WorkspaceMember,
)
from app.periods import Period
from app.plans import free_app_ids
from app.repositories.metrics import Scope
from app.schemas import AppLinkOut, AppLinkUpdate, ConnectBody, CredentialFieldOut, IntegrationOut, SyncRunOut
from app.security import decrypt_credentials, encrypt_credentials
from app.services import sync as live
from app.services.analytics import load_revenue, load_subscriptions
from app.services.demo_sync import run_demo_sync

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


def _per_app(db, i: Integration, currency: str) -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    """Gross revenue (ad earnings for AdMob), active subscriptions and downloads per application,
    last 30 days, counting only this provider's records."""
    if not i.app_links or i.status not in ("connected", "error"):
        return {}, {}, {}
    p = Period(date.today() - timedelta(days=29), date.today())
    scope = Scope(workspace_id=i.workspace_id, providers=frozenset({i.provider}), currency=currency)
    revenue = {app_id: t.gross for app_id, t in load_revenue(db, scope, p).by_app.items()}
    subs = load_subscriptions(db, scope, Period(p.end, p.end)).by_app
    downloads = db.execute(
        select(DailyAnalytics.application_id, func.sum(DailyAnalytics.downloads))
        .where(
            DailyAnalytics.workspace_id == i.workspace_id,
            DailyAnalytics.provider == i.provider,
            DailyAnalytics.day >= p.start,
        )
        .group_by(DailyAnalytics.application_id)
    ).all()
    return (
        revenue,
        {app_id: int(v.get("active", 0)) for app_id, v in subs.items()},
        {app_id: int(n or 0) for app_id, n in downloads},
    )


def _out(db, i: Integration) -> IntegrationOut:
    a = REGISTRY[i.provider]
    ws = db.get(Workspace, i.workspace_id)
    currency = ws.currency
    revenue, subs, downloads = _per_app(db, i, currency)
    free_apps = free_app_ids(db, ws)
    if free_apps is not None:  # the free plan shows the figures of a few applications
        revenue, subs, downloads = (
            {k: v for k, v in d.items() if k in free_apps} for d in (revenue, subs, downloads)
        )
    last = i.sync_runs[0] if i.sync_runs else None
    names = {}
    if i.app_links:
        ids = {link.application_id for link in i.app_links}
        names = dict(
            db.execute(select(Application.id, Application.name).where(Application.id.in_(ids))).all()
        )
    next_sync = None
    if i.status in ("connected", "error") and i.credential is not None and get_settings().scheduler_enabled:
        base = i.last_synced_at or (last.started_at if last else None)
        next_sync = base + timedelta(hours=get_settings().sync_interval_hours) if base else datetime.now()
    return IntegrationOut(
        provider=i.provider,
        display_name=a.display_name,
        description=a.description,
        capabilities=list(a.capabilities),
        docs_url=a.docs_url,
        status=i.status,
        live_supported=a.live_supported,
        demo_supported=a.demo_supported,
        credential_fields=[CredentialFieldOut(**f.__dict__) for f in a.credential_fields],
        last_synced_at=i.last_synced_at if i.status != "not_connected" else None,
        last_error=i.last_error,
        last_sync=SyncRunOut.model_validate(last) if last and i.status != "not_connected" else None,
        has_credentials=i.credential is not None,
        public_credentials=dict(i.credential.public) if i.credential is not None else {},
        app_links=[
            AppLinkOut(
                id=link.id,
                external_ref=link.external_ref,
                external_name=link.external_name,
                application_id=link.application_id,
                application_name=names.get(link.application_id, ""),
                revenue_30d_minor=revenue.get(link.application_id, 0),
                active_subscriptions=subs.get(link.application_id, 0),
                downloads_30d=downloads.get(link.application_id, 0),
            )
            for link in i.app_links
        ],
        next_sync_at=next_sync,
        oauth_available=_oauth_available(i.provider),
        currency=currency,
    )


def _oauth_available(provider: str) -> bool:
    cfg = get_settings()
    if provider == "google_ads":  # signing in is not enough: the API also wants a developer token
        return cfg.google_oauth_configured and bool(cfg.google_ads_developer_token)
    return provider == "admob" and cfg.google_oauth_configured


def _get(db, ws, provider: str) -> Integration:
    if get_adapter(provider) is None:
        raise HTTPException(404, "Unknown provider")
    i = db.scalar(
        select(Integration).where(Integration.workspace_id == ws.id, Integration.provider == provider)
    )
    if i is None:
        i = Integration(workspace_id=ws.id, provider=provider, status="not_connected")
        db.add(i)
        db.flush()
    return i


def _background_sync(integration_id: int) -> None:
    with SessionLocal() as db:
        i = db.get(Integration, integration_id)
        if i is not None and i.status in ("connected", "error"):
            with contextlib.suppress(live.SyncInProgress):  # "Sync now" got there first
                live.run_live_sync(db, i)


@router.get("", response_model=list[IntegrationOut])
def list_integrations(db: DB, ws: WS):
    rows = {i.provider: i for i in db.scalars(select(Integration).where(Integration.workspace_id == ws.id))}
    out = [_out(db, rows[p] if p in rows else _get(db, ws, p)) for p in REGISTRY]
    db.commit()
    return out


@router.post("/{provider}/demo", response_model=IntegrationOut)
def enable_demo(db: DB, ws: WS, provider: str):
    """Switch an integration to demo mode. No credentials are requested or stored."""
    i = _get(db, ws, provider)
    if not REGISTRY[provider].demo_supported:
        raise HTTPException(409, f"There is no demo data for {REGISTRY[provider].display_name}.")
    if i.status in ("connected", "error") and i.credential is not None:
        raise HTTPException(409, "Integration is connected to a live account. Disconnect it first.")
    i.status = "demo"
    run = run_demo_sync(db, i)
    db.add(
        Notification(
            workspace_id=ws.id,
            kind="sync",
            template="demo_enabled",
            params={
                "provider": REGISTRY[provider].display_name,
                "inserted": run.records_inserted,
                "dupes": run.duplicates_skipped,
            },
            title=f"{REGISTRY[provider].display_name} demo enabled",
            body=f"Demo sync finished: {run.records_inserted:,} new, "
            f"{run.duplicates_skipped:,} already stored.",
            link="/integrations",
            created_at=run.finished_at,
        )
    )
    db.commit()
    db.refresh(i)
    return _out(db, i)


@router.post("/{provider}/connect", response_model=IntegrationOut)
def connect_live(db: DB, owner: OwnerMembership, provider: str, body: ConnectBody, tasks: BackgroundTasks):
    """Validate credentials with the provider, store them encrypted and start the first sync. Owner only.

    Credentials are never returned by any endpoint; only non-secret fields (IDs) are echoed back.
    """
    ws = owner.workspace
    i = _get(db, ws, provider)
    try:
        live.connect(db, i, body.credentials)
    except InvalidCredentials as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    except ProviderError as e:
        db.rollback()
        raise HTTPException(502, str(e)) from e
    _connected(db, ws.id, i, tasks)
    db.refresh(i)
    return _out(db, i)


def _connected(db, ws_id: int, i: Integration, tasks: BackgroundTasks) -> None:
    db.add(
        Notification(
            workspace_id=ws_id,
            kind="sync",
            template="live_connected",
            params={"provider": REGISTRY[i.provider].display_name},
            title=f"{REGISTRY[i.provider].display_name} connected",
            body="Credentials verified and stored encrypted. The first sync is running.",
            link="/integrations",
            created_at=datetime.now(),
        )
    )
    db.commit()
    tasks.add_task(_background_sync, i.id)


# ----------------------------------------------- AdMob, Google Ads: Sign in with Google
OAUTH_CALLBACK = "/api/integrations/{provider}/oauth/callback"
OAUTH_SCOPES = {"admob": ADMOB_SCOPE, "google_ads": GOOGLE_ADS_SCOPE}
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"


def _allowed_origin(origin: str, request: Request) -> str:
    cfg = get_settings()
    origin = origin.rstrip("/")
    allowed = {o.rstrip("/") for o in cfg.cors_origin_list}
    if cfg.public_url:
        allowed.add(cfg.public_url.rstrip("/"))
    allowed.add(str(request.base_url).rstrip("/"))
    if origin not in allowed:
        raise HTTPException(422, "This address is not allowed; set PUBLIC_URL on the server.")
    return origin


@router.get("/{provider}/oauth/start")
def google_oauth_start(
    provider: str, owner: OwnerMembership, user: CurrentUser, request: Request, origin: str = ""
):
    """The Google consent URL. The browser goes there, Google comes back to the callback. Owner only."""
    cfg = get_settings()
    if not _oauth_available(provider):
        raise HTTPException(404, "Sign in with Google is not set up on this server.")
    origin = _allowed_origin(origin or cfg.public_url or str(request.base_url), request)
    state = encrypt_credentials(
        {
            "ws": owner.workspace.id,
            "uid": user.id,
            "provider": provider,
            "origin": origin,
            "exp": int(time.time()) + 600,
            "nonce": secrets.token_urlsafe(8),
        }
    )
    params = {
        "client_id": cfg.google_oauth_client_id,
        "redirect_uri": origin + OAUTH_CALLBACK.format(provider=provider),
        "response_type": "code",
        "scope": OAUTH_SCOPES[provider],
        "access_type": "offline",
        "prompt": "consent",  # always return a refresh token
        "include_granted_scopes": "true",
        "state": state,
    }
    return {"url": f"{GOOGLE_AUTH_URL}?{urlencode(params)}"}


@router.get("/{provider}/oauth/callback", include_in_schema=False)
def google_oauth_callback(
    provider: str,
    request: Request,
    db: DB,
    tasks: BackgroundTasks,
    code: str = "",
    state: str = "",
    error: str = "",
):
    if provider not in OAUTH_SCOPES:
        raise HTTPException(404, "Unknown provider")
    cfg = get_settings()
    try:
        st = decrypt_credentials(state)
    except Exception:
        raise HTTPException(
            400, "Invalid or expired sign-in request. Start again from Integrations."
        ) from None
    if st.get("provider", "admob") != provider:
        raise HTTPException(400, "Invalid or expired sign-in request. Start again from Integrations.")
    origin, name = st.get("origin", ""), REGISTRY[provider].display_name

    def back(**params: str) -> RedirectResponse:
        return RedirectResponse(f"{origin}/integrations?{urlencode({'provider': provider, **params})}", 303)

    if st.get("exp", 0) < time.time():
        return back(oauth_error="The sign-in took too long. Try again.")
    if error or not code:
        return back(
            oauth_error="Google sign-in was cancelled." if error == "access_denied" else (error or "No code")
        )
    # The person finishing the sign-in must still be an owner of the workspace that started it.
    token = token_from_request(request)[0]
    resolved = resolve_session(db, token) if token else None
    if resolved is None or resolved[1].id != st.get("uid"):
        return back(oauth_error=f"Sign in to DevPulse first, then connect {name} again.")
    role = db.scalar(
        select(WorkspaceMember.role).where(
            WorkspaceMember.workspace_id == st["ws"], WorkspaceMember.user_id == resolved[1].id
        )
    )
    if role != "owner":
        return back(oauth_error=f"Only a workspace owner can connect {name}.")
    try:
        with live.make_http_client() as http:
            resp = http.post(
                TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": cfg.google_oauth_client_id,
                    "client_secret": cfg.google_oauth_client_secret,
                    "redirect_uri": origin + OAUTH_CALLBACK.format(provider=provider),
                },
            )
            if resp.status_code >= 400:
                return back(
                    oauth_error=f"Google refused the sign-in ({resp.json().get('error', resp.status_code)})."
                )
            tokens = resp.json()
            refresh = tokens.get("refresh_token")
            if not refresh:
                return back(oauth_error="Google did not return a refresh token. Try again.")
            extra = {}
            if provider == "admob":
                extra["publisher_id"] = first_publisher_id(http, tokens["access_token"])
    except ProviderError as e:
        return back(oauth_error=str(e))
    except httpx.HTTPError as e:
        return back(oauth_error=f"Could not reach Google: {type(e).__name__}")

    ws = db.get(Workspace, st["ws"])
    i = _get(db, ws, provider)
    try:
        live.connect(
            db,
            i,
            {
                "client_id": cfg.google_oauth_client_id,
                "client_secret": cfg.google_oauth_client_secret,
                "refresh_token": refresh,
                **extra,
            },
        )
    except ProviderError as e:
        db.rollback()
        return back(oauth_error=str(e))
    _connected(db, ws.id, i, tasks)
    return back(oauth="connected")


@router.post("/{provider}/disconnect", response_model=IntegrationOut)
def disconnect(db: DB, owner: OwnerMembership, provider: str):
    """Disconnect and delete stored credentials. Records are kept but excluded from reports. Owner only."""
    ws = owner.workspace
    i = _get(db, ws, provider)
    live.disconnect(db, i)
    db.commit()
    db.refresh(i)
    return _out(db, i)


@router.post("/{provider}/sync", response_model=IntegrationOut)
def sync(db: DB, ws: WS, provider: str):
    """Sync now. Demo integrations regenerate demo data; live ones call the provider API."""
    i = _get(db, ws, provider)
    if i.status == "demo":
        run_demo_sync(db, i)
    elif i.status in ("connected", "error") and i.credential is not None:
        try:
            live.run_live_sync(db, i)
        except live.SyncInProgress:
            raise HTTPException(409, "A sync of this integration is already running.") from None
    else:
        raise HTTPException(409, "Connect the integration or enable demo mode first.")
    db.refresh(i)
    return _out(db, i)


@router.patch("/{provider}/links/{link_id}", response_model=IntegrationOut)
def relink(db: DB, owner: OwnerMembership, provider: str, link_id: int, body: AppLinkUpdate):
    """Attach a provider app (SKU, package, AdMob app…) to another application; moves its records.

    Owner only.
    """
    ws = owner.workspace
    i = _get(db, ws, provider)
    link = db.get(AppLink, link_id)
    target = db.get(Application, body.application_id)
    if link is None or link.integration_id != i.id:
        raise HTTPException(404, "Link not found")
    if target is None or target.workspace_id != ws.id or target.is_demo:
        raise HTTPException(422, "Choose one of your own (non-demo) applications.")
    if link.application_id != target.id:
        live.move_link(db, i, link, target.id)
        try:
            db.commit()
        except IntegrityError as e:
            db.rollback()
            raise HTTPException(
                409, "The target application already has data from this provider for those days."
            ) from e
    db.refresh(i)
    return _out(db, i)
