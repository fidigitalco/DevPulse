from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import delete, func, select, update

from app.api.deps import DB, WS, CurrentUser, OwnerMembership
from app.config import get_settings
from app.currency import currency_list, is_supported
from app.demo.seed import _create_demo_apps, refresh_demo_metrics
from app.integrations import REGISTRY
from app.models import (
    AdCampaign,
    Application,
    AppLink,
    Integration,
    IntegrationCredential,
    Notification,
    User,
)
from app.repositories.metrics import MANUAL
from app.schemas import (
    CurrencyOut,
    FeaturesOut,
    NotificationOut,
    PlanOut,
    SettingsOut,
    UserOut,
    UserUpdate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services.account_mail import send_verification

router = APIRouter(prefix="/api", tags=["settings"])


def _settings(db, user: User, ws) -> SettingsOut:
    from app.api.billing import plan_out

    cfg = get_settings()
    return SettingsOut(
        user=UserOut.model_validate(user),
        workspace=WorkspaceOut.model_validate(ws),
        currencies=[CurrencyOut(**c.__dict__) for c in currency_list(db)],
        features=FeaturesOut(
            email=cfg.smtp_configured,
            email_links=cfg.email_links_configured,
            telegram_bot=bool(cfg.telegram_bot_token),
            ai_insights=cfg.insights_provider == "anthropic" and bool(cfg.anthropic_api_key),
            scheduler=cfg.scheduler_enabled,
            sync_interval_hours=cfg.sync_interval_hours,
        ),
        plan=PlanOut(**plan_out(ws)),
    )


@router.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "insights_provider": get_settings().insights_provider}


@router.get("/settings", response_model=SettingsOut)
def read_settings(db: DB, user: CurrentUser, ws: WS):
    return _settings(db, user, ws)


@router.patch("/me", response_model=UserOut)
def update_me(db: DB, user: CurrentUser, body: UserUpdate, tasks: BackgroundTasks):
    data = body.model_dump(exclude_unset=True)
    if "name" in data:
        data["name"] = data["name"].strip()
        if not data["name"]:
            raise HTTPException(422, "Name must not be blank")
    if "email" in data:
        data["email"] = data["email"].strip().lower()
        taken = db.scalar(select(User.id).where(func.lower(User.email) == data["email"], User.id != user.id))
        if taken:
            raise HTTPException(409, "An account with this email already exists.")
    moved = data.get("email", user.email) != user.email
    for k, v in data.items():
        setattr(user, k, v)
    if moved:  # the new address has to be proved again
        user.email_verified_at = None
    db.commit()
    if moved:
        tasks.add_task(send_verification, user.id)
    return UserOut.model_validate(user)


@router.patch("/workspace", response_model=WorkspaceOut)
def update_workspace(db: DB, ws: WS, body: WorkspaceUpdate):
    data = body.model_dump(exclude_unset=True)
    if "currency" in data:
        data["currency"] = data["currency"].upper()
        if not is_supported(db, data["currency"]):
            raise HTTPException(422, f"No exchange rates are available for {data['currency']} yet.")
    if "name" in data:
        data["name"] = data["name"].strip()
        if not data["name"]:
            raise HTTPException(422, "Name must not be blank")
    for k, v in data.items():
        setattr(ws, k, v)
    db.commit()
    return WorkspaceOut.model_validate(ws)


@router.post("/notifications/test-email")
def test_email(db: DB, user: CurrentUser, ws: WS):
    """Send a test e-mail to the signed-in user's address using the server's SMTP settings."""
    from app.services.notify import EmailNotConfigured, send_test

    try:
        return {"sent_to": send_test(db, ws.id, user)}
    except EmailNotConfigured as e:
        raise HTTPException(409, str(e)) from e
    except OSError as e:
        raise HTTPException(502, f"The SMTP server could not be reached ({type(e).__name__}).") from e
    except Exception as e:  # smtplib errors (authentication, recipient refused, …)
        raise HTTPException(502, f"The SMTP server rejected the message: {e}") from e


@router.post("/fx/refresh")
def refresh_fx(db: DB, ws: WS):
    """Fetch the latest ECB reference rates now (normally done daily by the scheduler)."""
    from app.currency import latest_rate_day, refresh_rates

    try:
        days = refresh_rates(db)
    except Exception as e:  # network errors
        db.rollback()
        raise HTTPException(502, f"Exchange rates could not be downloaded ({type(e).__name__}).") from e
    return {"days": days, "latest": latest_rate_day(db)}


# ------------------------------------------------------------- notifications
@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(db: DB, ws: WS):
    return db.scalars(
        select(Notification)
        .where(Notification.workspace_id == ws.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(db: DB, ws: WS, notification_id: int):
    n = db.get(Notification, notification_id)
    if n is None or n.workspace_id != ws.id:
        raise HTTPException(404, "Notification not found")
    n.read_at = n.read_at or datetime.now()
    db.commit()
    return n


@router.post("/notifications/read-all", status_code=204)
def mark_all_read(db: DB, ws: WS):
    db.execute(
        update(Notification)
        .where(Notification.workspace_id == ws.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now())
    )
    db.commit()


# ---------------------------------------------------------------- demo data
@router.post("/demo/reset", status_code=204)
def reset_demo(db: DB, owner: OwnerMembership):
    """Restore the initial demo state. Owner only.

    Live integrations, their credentials and their linked apps are kept; every other application
    in the workspace (demo or user-created) is deleted.
    """
    ws = owner.workspace
    live_apps = select(AppLink.application_id)
    live_integrations = select(IntegrationCredential.integration_id)
    db.execute(delete(Application).where(Application.workspace_id == ws.id, Application.id.not_in(live_apps)))
    db.execute(delete(Notification).where(Notification.workspace_id == ws.id))
    db.execute(delete(AdCampaign).where(AdCampaign.workspace_id == ws.id, AdCampaign.provider == MANUAL))
    db.execute(
        update(Integration)
        .where(
            Integration.workspace_id == ws.id,
            Integration.id.not_in(live_integrations),
            Integration.provider.in_([p for p, a in REGISTRY.items() if a.demo_supported]),
        )
        .values(status="demo", last_synced_at=None, last_error=None)
    )
    # Providers added since the workspace was created have no row yet.
    have = set(db.scalars(select(Integration.provider).where(Integration.workspace_id == ws.id)))
    for provider, adapter in REGISTRY.items():
        if adapter.demo_supported and provider not in have:
            db.add(Integration(workspace_id=ws.id, provider=provider, status="demo"))
    _create_demo_apps(db, ws)
    db.commit()
    refresh_demo_metrics(db, ws)


@router.post("/demo/clear", status_code=204)
def clear_demo(db: DB, owner: OwnerMembership):
    """Remove all demo applications and data and disconnect demo integrations. Owner only."""
    ws = owner.workspace
    db.execute(delete(Application).where(Application.workspace_id == ws.id, Application.is_demo.is_(True)))
    db.execute(delete(AdCampaign).where(AdCampaign.workspace_id == ws.id, AdCampaign.is_demo.is_(True)))
    db.execute(
        update(Integration)
        .where(Integration.workspace_id == ws.id, Integration.status == "demo")
        .values(status="not_connected", last_synced_at=None)
    )
    db.commit()
