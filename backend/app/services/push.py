"""Push notifications through Firebase Cloud Messaging (HTTP v1 API).

Each application stores its own Firebase service account (encrypted). FCM delivers to Android
and to iOS apps that use the Firebase SDK, so one credential covers both platforms. Tokens FCM
reports as unregistered are deleted.
"""

from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_, select, true
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.integrations import make_http_client
from app.integrations.base import ProviderError
from app.integrations.google_auth import service_account_token
from app.models import Application, AppUser, PushCampaign, PushDevice
from app.security import decrypt_credentials

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
FCM = "https://fcm.googleapis.com/v1/projects/{project}/messages:send"
INACTIVE_DAYS = 14
MAX_TOKENS = 10_000
GONE = ("UNREGISTERED", "NOT_FOUND", "INVALID_ARGUMENT")


def target_clause(target: str, user_id: int | None, now: datetime):
    premium = and_(
        AppUser.premium.is_(True), or_(AppUser.premium_until.is_(None), AppUser.premium_until > now)
    )
    return {
        "all": true(),
        "premium": premium,
        "free": ~premium,
        # On a free trial now.
        "trial": and_(premium, AppUser.premium_source == "trial"),
        # A store subscription that ends within a week.
        "expiring": and_(
            premium,
            AppUser.premium_source == "store",
            AppUser.premium_until.is_not(None),
            AppUser.premium_until <= now + timedelta(days=7),
        ),
        # Not Pro and, as far as DevPulse has heard, never was (no trial, grant or subscription).
        "never_pro": and_(~premium, AppUser.ever_premium.is_(False)),
        "inactive": AppUser.last_seen_at < now - timedelta(days=INACTIVE_DAYS),
        "user": AppUser.id == user_id,
    }[target]


def audience(
    db: Session, app: Application, target: str, user_id: int | None
) -> tuple[int, list[tuple[int, str]]]:
    """(users matched, [(device id, token)]) for a campaign."""
    now = datetime.now()
    users = select(AppUser.id).where(
        AppUser.application_id == app.id, AppUser.deleted_at.is_(None), target_clause(target, user_id, now)
    )
    matched = len(db.scalars(users).all())
    devices = db.execute(
        select(PushDevice.id, PushDevice.token).where(PushDevice.app_user_id.in_(users)).limit(MAX_TOKENS)
    ).all()
    return matched, [(d, t) for d, t in devices]


def send_campaign(campaign_id: int) -> None:
    """Runs after the request returns (BackgroundTasks); records the outcome on the campaign."""
    with SessionLocal() as db:
        c = db.get(PushCampaign, campaign_id)
        app = db.get(Application, c.application_id)
        _, devices = audience(db, app, c.target, c.target_user_id)
        try:
            creds = decrypt_credentials(app.push_credential)
            with make_http_client() as http:
                token = service_account_token(http, creds["service_account_json"], SCOPE, "Firebase")
                headers = {"Authorization": f"Bearer {token}"}
                gone: list[int] = []
                for device_id, push_token in devices:
                    resp = http.post(
                        FCM.format(project=app.push_project),
                        headers=headers,
                        json={
                            "message": {
                                "token": push_token,
                                "notification": {"title": c.title, "body": c.body},
                            }
                        },
                    )
                    if resp.status_code == 200:
                        c.delivered += 1
                        continue
                    c.failed += 1
                    status = _error_status(resp)
                    if resp.status_code in (401, 403):
                        raise ProviderError(
                            f"Firebase refused the credentials ({resp.status_code} {status})."
                        )
                    if status in GONE:
                        gone.append(device_id)
                if gone:
                    db.execute(delete(PushDevice).where(PushDevice.id.in_(gone)))
            c.status = "sent"
        except Exception as e:  # noqa: BLE001 - the campaign records any failure
            c.status = "failed"
            c.error = str(e)[:500]
        db.commit()


def _error_status(resp) -> str:
    try:
        body = resp.json()
    except ValueError:
        return ""
    err = body.get("error") or {}
    for d in err.get("details") or []:
        if d.get("errorCode"):
            return d["errorCode"]
    return err.get("status", "")
