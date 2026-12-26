"""Live activity notifications: new sign-ups, deleted accounts, new Premium users and payments.

Each event becomes an in-app notification (the bell, which also plays a sound in the browser).
Events of one kind for one app within an hour are counted in a single unread notification, so a
backend that sends a hundred users at once does not produce a hundred notifications. When a new
notification is started, the workspace's Telegram / Slack / Discord channels get it too.

Live notifications are part of Pro. Every kind follows the workspace owner's notification
preferences (on by default).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, Notification, User, Workspace

log = logging.getLogger(__name__)

COALESCE = timedelta(hours=1)
# A user DevPulse first hears of now but who signed up earlier (a backend sending its existing
# users) is not announced as a new sign-up.
RECENT = timedelta(days=2)

# event -> (owner preference, link)
EVENTS: dict[str, tuple[str, str]] = {
    "new_user": ("new_users", "/users"),
    "deleted_user": ("deleted_users", "/users"),
    "new_premium": ("payments", "/premium"),
    "payment": ("payments", "/revenue"),
}

# English text is stored on the notification (e-mail and older clients); the web app translates
# from the template. Channel messages are written in the owner's language.
TEXT: dict[str, dict[str, tuple[str, str]]] = {
    "en": {
        "new_user": ("New sign-ups in {app}", "{count} new user(s) signed up."),
        "deleted_user": ("Accounts deleted in {app}", "{count} account(s) deleted."),
        "new_premium": ("New Premium in {app}", "{count} user(s) started Premium."),
        "payment": ("New payments from {app}", "{count} new payment(s){amount}."),
    },
    "az": {
        "new_user": ("{app}: yeni qeydiyyat", "{count} yeni istifadəçi qeydiyyatdan keçdi."),
        "deleted_user": ("{app}: hesab silindi", "{count} hesab silindi."),
        "new_premium": ("{app}: yeni Premium", "{count} istifadəçi Premium aldı."),
        "payment": ("{app}: yeni ödəniş", "{count} yeni ödəniş{amount}."),
    },
    "tr": {
        "new_user": ("{app}: yeni kayıt", "{count} yeni kullanıcı kaydoldu."),
        "deleted_user": ("{app}: hesap silindi", "{count} hesap silindi."),
        "new_premium": ("{app}: yeni Premium", "{count} kullanıcı Premium aldı."),
        "payment": ("{app}: yeni ödeme", "{count} yeni ödeme{amount}."),
    },
    "ru": {
        "new_user": ("{app}: новые регистрации", "Новых пользователей: {count}."),
        "deleted_user": ("{app}: удалены аккаунты", "Удалено аккаунтов: {count}."),
        "new_premium": ("{app}: новый Premium", "Оформили Premium: {count}."),
        "payment": ("{app}: новые платежи", "Новых платежей: {count}{amount}."),
    },
}
ICONS = {"new_user": "🆕", "deleted_user": "🗑️", "new_premium": "⭐", "payment": "💰"}


def _owner(db: Session, workspace_id: int) -> User | None:
    ws = db.get(Workspace, workspace_id)
    return db.get(User, ws.owner_id) if ws and ws.owner_id else None


def wants(db: Session, workspace_id: int, event: str) -> bool:
    owner = _owner(db, workspace_id)
    prefs = (owner.notification_prefs if owner else None) or {}
    return bool(prefs.get(EVENTS[event][0], True))


def _amount(params: dict) -> str:
    if params.get("amount_minor") is None or not params.get("currency"):
        return ""
    from app.currency import minor_unit

    cur = params["currency"]
    return f" ({params['amount_minor'] / 10 ** minor_unit(cur):,.2f} {cur})"


def _text(lang: str | None, event: str, params: dict) -> tuple[str, str]:
    code = (lang or "en").split("-")[0].lower()
    title, body = TEXT.get(code, TEXT["en"])[event]
    values = {**params, "amount": _amount(params)}
    return title.format(**values), body.format(**values)


def note(
    db: Session,
    workspace_id: int,
    event: str,
    *,
    app: Application | None = None,
    label: str | None = None,
    count: int = 1,
    amount_minor: int | None = None,
    currency: str | None = None,
    now: datetime | None = None,
) -> Notification | None:
    """Record ``count`` events of one kind. Returns the notification, or None when turned off."""
    if count <= 0 or not wants(db, workspace_id, event):
        return None
    from app.plans import features

    ws = db.get(Workspace, workspace_id)
    if ws is None or "live_alerts" not in features(ws):
        return None  # live notifications are part of Pro
    if app is not None and app.is_demo:
        return None
    now = now or datetime.now()
    name = label or (app.name if app else "")
    template = f"activity_{event}"
    candidates = db.scalars(
        select(Notification)
        .where(
            Notification.workspace_id == workspace_id,
            Notification.template == template,
            Notification.read_at.is_(None),
            Notification.created_at >= now - COALESCE,
        )
        .order_by(Notification.created_at.desc())
    ).all()
    existing = next((c for c in candidates if (c.params or {}).get("app") == name), None)
    if existing is not None:
        params = dict(existing.params or {})
        params["count"] = int(params.get("count", 0)) + count
        if amount_minor is not None and params.get("currency") == currency:
            params["amount_minor"] = int(params.get("amount_minor", 0)) + amount_minor
        else:  # another currency: the count stays, the sum would be wrong
            params.pop("amount_minor", None)
        params["amount"] = _amount(params)  # shown as is by the web app
        existing.params = params
        existing.title, existing.body = _text("en", event, params)
        existing.created_at = now  # moves it to the top and lets the browser chime again
        return existing
    params: dict = {"app": name, "count": count}
    if amount_minor is not None and currency:
        params.update(amount_minor=amount_minor, currency=currency)
    params["amount"] = _amount(params)
    title, body = _text("en", event, params)
    n = Notification(
        workspace_id=workspace_id,
        kind="activity",
        template=template,
        params=params,
        title=title[:160],
        body=body,
        link=EVENTS[event][1],
        created_at=now,
    )
    db.add(n)
    _to_channels(db, workspace_id, event, params)
    return n


def _to_channels(db: Session, workspace_id: int, event: str, params: dict) -> None:
    from app.services.channels import send_alert_text

    owner = _owner(db, workspace_id)
    title, body = _text(owner.language if owner else None, event, params)
    try:
        send_alert_text(db, workspace_id, f"{ICONS[event]} {title}\n{body}")
    except Exception:  # noqa: BLE001 - a channel must never break ingestion or a sync
        log.warning("activity alert to channels failed", exc_info=True)


def is_recent_signup(first_seen_at: datetime, now: datetime) -> bool:
    return first_seen_at >= now - RECENT


# ------------------------------------------------------------------ store payments
PAYMENT_KINDS = ("subscription", "purchase")
PAYMENT_DAYS = 7  # store reports arrive a day or two late; older rows are history, not news


def revenue_snapshot(db: Session, workspace_id: int, provider: str) -> dict[tuple[int, str], tuple[int, int]]:
    """(application, currency) -> (payments, amount) of recent payments one provider reported."""
    from datetime import date

    from sqlalchemy import func

    from app.models import RevenueRecord

    since = date.today() - timedelta(days=PAYMENT_DAYS)
    rows = db.execute(
        select(
            RevenueRecord.application_id,
            RevenueRecord.currency,
            func.count(RevenueRecord.id),
            func.coalesce(func.sum(RevenueRecord.amount_minor), 0),
        )
        .where(
            RevenueRecord.workspace_id == workspace_id,
            RevenueRecord.provider == provider,
            RevenueRecord.kind.in_(PAYMENT_KINDS),
            RevenueRecord.occurred_on >= since,
        )
        .group_by(RevenueRecord.application_id, RevenueRecord.currency)
    ).all()
    return {(a, c): (int(n), int(s)) for a, c, n, s in rows}


def announce_payments(db: Session, workspace_id: int, before: dict, after: dict) -> int:
    """One payment notification per app for the payments a sync added. Returns how many payments."""
    total = 0
    by_app: dict[int, list[tuple[str, int, int]]] = {}
    for (app_id, currency), (n, amount) in after.items():
        n0, a0 = before.get((app_id, currency), (0, 0))
        if n > n0:
            by_app.setdefault(app_id, []).append((currency, n - n0, amount - a0))
    for app_id, parts in by_app.items():
        app = db.get(Application, app_id)
        if app is None:
            continue
        count = sum(p[1] for p in parts)
        single = parts[0] if len(parts) == 1 else None
        note(
            db,
            workspace_id,
            "payment",
            app=app,
            count=count,
            amount_minor=single[2] if single else None,
            currency=single[0] if single else None,
        )
        total += count
    return total
