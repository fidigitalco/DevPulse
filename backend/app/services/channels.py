"""Messages to Telegram, Slack and Discord: the daily report and alerts.

Slack and Discord use an incoming webhook the user creates. Only addresses on those two services are
accepted, so a webhook cannot be pointed at this server's own network.

Telegram: DevPulse shows a link with a one-time code; opening it sends ``/start <code>`` to the bot,
and the chat that sent the code becomes the channel. The bot is the server's (TELEGRAM_BOT_TOKEN) or
the user's own. Tokens and webhook addresses are stored encrypted and never returned.
"""

import logging
import re
import secrets
from dataclasses import replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.integrations import make_http_client
from app.models import MessageChannel, StoreReview, User, Workspace
from app.periods import Period
from app.plans import effective_plan
from app.security import CredentialDecryptError, decrypt_credentials, encrypt_credentials

log = logging.getLogger(__name__)
TELEGRAM = "https://api.telegram.org"
WEBHOOKS = {
    "slack": re.compile(r"https://hooks\.slack\.com/(services|workflows|triggers)/[\w/\-]+"),
    "discord": re.compile(r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w\-]+"),
}
BOT_TOKEN = re.compile(r"\d{5,}:[\w\-]{30,}")


class ChannelError(RuntimeError):
    """Something the user can fix; the message is shown to them."""


def _secret(ch: MessageChannel) -> dict[str, str]:
    try:
        return decrypt_credentials(ch.ciphertext)
    except CredentialDecryptError as e:
        raise ChannelError(
            "The stored address can no longer be read. Remove this channel and add it again."
        ) from e


def _bot_token(ch: MessageChannel) -> str:
    token = _secret(ch).get("token") or get_settings().telegram_bot_token
    if not token:
        raise ChannelError("This server no longer has a Telegram bot. Add the channel with your own bot.")
    return token


def _telegram(http: httpx.Client, token: str, method: str, body: dict | None = None):
    try:
        resp = http.post(f"{TELEGRAM}/bot{token}/{method}", json=body or {})
        data = resp.json()
    except httpx.HTTPError as e:  # the address contains the token: only the error's type is shown
        raise ChannelError(f"Telegram could not be reached ({type(e).__name__}).") from None
    except ValueError:
        raise ChannelError(f"Telegram answered HTTP {resp.status_code}.") from None
    if not data.get("ok"):
        if resp.status_code in (401, 404):
            raise ChannelError("Telegram does not accept this bot token.")
        raise ChannelError(f"Telegram: {str(data.get('description') or resp.status_code)[:200]}")
    return data["result"]


# ------------------------------------------------------------------ connecting
def create_channel(db: Session, ws: Workspace, kind: str, secret: str) -> tuple[MessageChannel, str | None]:
    """Create a channel. Returns it and, for Telegram, the link that connects the chat."""
    secret = secret.strip()
    ch = MessageChannel(workspace_id=ws.id, kind=kind, created_at=datetime.now())
    link = None
    with make_http_client() as http:
        if kind == "telegram":
            if secret and not BOT_TOKEN.fullmatch(secret):
                raise ChannelError("A bot token looks like 123456789:AA… Copy it from @BotFather.")
            token = secret or get_settings().telegram_bot_token
            if not token:
                raise ChannelError("Paste the token of your own bot; this server has none.")
            username = _telegram(http, token, "getMe")["username"]
            ch.pending_code = secrets.token_urlsafe(18)
            ch.label = f"@{username}"
            ch.ciphertext = encrypt_credentials({"token": secret})
            link = connect_url(ch)
        else:
            if not WEBHOOKS[kind].fullmatch(secret):
                name = kind.capitalize()
                raise ChannelError(f"This is not a {name} webhook address.")
            ch.label = kind.capitalize()
            ch.ciphertext = encrypt_credentials({"url": secret})
            _deliver(http, ch, _text(db, ws, "ch_test"))  # proves the address before it is saved
    db.add(ch)
    db.commit()
    return ch, link


def connect_url(ch: MessageChannel) -> str | None:
    if ch.kind != "telegram" or not ch.pending_code:
        return None
    return f"https://t.me/{ch.label.removeprefix('@')}?start={ch.pending_code}"


def confirm_telegram(db: Session, ws: Workspace, ch: MessageChannel) -> bool:
    """Look for ``/start <code>`` among the bot's latest messages; True once the chat is known."""
    if not ch.pending_code:
        return True
    token = _bot_token(ch)
    with make_http_client() as http:
        # The newest 100 updates: a shared bot can have more waiting than one request returns.
        updates = _telegram(http, token, "getUpdates", {"offset": -100, "limit": 100})
        for u in reversed(updates):
            msg = u.get("message") or u.get("channel_post") or {}
            if str(msg.get("text") or "").split()[-1:] != [ch.pending_code]:
                continue
            chat = msg["chat"]
            stored = _secret(ch)
            ch.ciphertext = encrypt_credentials({**stored, "chat_id": str(chat["id"])})
            ch.label = str(chat.get("title") or chat.get("first_name") or chat.get("username") or ch.label)[
                :120
            ]
            ch.pending_code = None
            ch.last_error = None
            db.commit()
            _deliver(http, ch, _text(db, ws, "ch_test"))
            return True
    return False


# -------------------------------------------------------------------- sending
def _deliver(http: httpx.Client, ch: MessageChannel, text: str) -> None:
    if ch.kind == "telegram":
        body = {"chat_id": _secret(ch).get("chat_id"), "text": text[:4000], "disable_web_page_preview": True}
        _telegram(http, _bot_token(ch), "sendMessage", body)
        return
    url = _secret(ch)["url"]
    # Plain text: nothing in an app's name or a review can become a link, a mention or formatting.
    if ch.kind == "slack":
        escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        body = {"text": escaped[:4000]}
    else:
        body = {"content": text[:1900], "allowed_mentions": {"parse": []}}
    try:
        resp = http.post(url, json=body)
    except httpx.HTTPError as e:
        raise ChannelError(f"{ch.kind.capitalize()} could not be reached ({type(e).__name__}).") from None
    if resp.status_code >= 400:
        raise ChannelError(f"{ch.kind.capitalize()} refused the message (HTTP {resp.status_code}).")


def send_to(db: Session, ch: MessageChannel, text: str) -> bool:
    """Send and remember the outcome. Never raises: a broken channel must not stop a sync."""
    if ch.pending_code:
        return False
    try:
        with make_http_client() as http:
            _deliver(http, ch, text)
    except ChannelError as e:
        ch.last_error = str(e)
        log.warning("channel %s: %s", ch.id, e)
        return False
    ch.last_error = None
    return True


def send_alert(db: Session, workspace_id: int, subject: str, body: str) -> int:
    ws = db.get(Workspace, workspace_id)
    if ws is None or effective_plan(ws) != "pro":
        return 0
    rows = db.scalars(
        select(MessageChannel).where(
            MessageChannel.workspace_id == workspace_id, MessageChannel.alerts.is_(True)
        )
    ).all()
    # The body starts with the subject for some alerts; do not say it twice.
    text = body if body.startswith(subject) else f"⚠️ {subject}\n\n{body}"
    return sum(send_to(db, ch, text) for ch in rows)


def send_alert_text(db: Session, workspace_id: int, text: str) -> int:
    """A ready message to the workspace's alert channels (Pro)."""
    ws = db.get(Workspace, workspace_id)
    if ws is None or effective_plan(ws) != "pro":
        return 0
    rows = db.scalars(
        select(MessageChannel).where(
            MessageChannel.workspace_id == workspace_id, MessageChannel.alerts.is_(True)
        )
    ).all()
    return sum(send_to(db, ch, text) for ch in rows)


# --------------------------------------------------------------- daily report
def _text(db: Session, ws: Workspace, key: str, **kw) -> str:
    from app.services.notify import _t

    user = db.get(User, ws.owner_id)
    return _t(user, key, **kw)


def workspace_now(ws: Workspace) -> datetime:
    try:
        return datetime.now(ZoneInfo(ws.timezone))
    except (ZoneInfoNotFoundError, ValueError):
        return datetime.now()


def _real(scope):
    """The scope without demo data, which is still there while only some platforms are connected."""
    return replace(scope, providers=scope.providers - scope.demo_providers, demo_providers=frozenset())


def daily_report(db: Session, ws: Workspace, day: date) -> str:
    """Yesterday's money and the last seven days, in the owner's language."""
    from app.repositories.metrics import app_names, make_scope
    from app.services import analytics as svc
    from app.services.notify import _money

    def t(key: str, **kw) -> str:
        return _text(db, ws, key, **kw)

    def money(v: int) -> str:
        return _money(v, ws.currency)

    def change(cur: float, prev: float) -> str:
        pct = svc.pct_change(cur, prev)
        return "" if pct is None else f" ({pct * 100:+,.0f}%)"

    scope = make_scope(db, ws.id, ws.currency)
    if scope.providers - scope.demo_providers:
        scope = _real(scope)
    p, week = Period(day, day), Period(day - timedelta(days=6), day)
    rev, before = svc.load_revenue(db, scope, p), svc.load_revenue(db, scope, p.previous())
    subs, eng = svc.load_subscriptions(db, scope, p), svc.load_engagement(db, scope, p)
    spend = svc.load_spend(db, scope, p).total.spend
    week_rev, week_prev = svc.load_revenue(db, scope, week), svc.load_revenue(db, scope, week.previous())
    week_spend = svc.load_spend(db, scope, week).total.spend
    reviews = db.scalar(
        select(func.count())
        .select_from(StoreReview)
        .where(
            StoreReview.workspace_id == ws.id,
            StoreReview.provider.in_(scope.providers),
            StoreReview.reviewed_at >= datetime.combine(day, datetime.min.time()),
            StoreReview.reviewed_at < datetime.combine(day + timedelta(days=1), datetime.min.time()),
        )
    )
    lines = [
        f"📊 {t('report_title', day=day.isoformat())}",
        "",
        f"{t('r_rev')}: {money(rev.total.gross)}{change(rev.total.gross, before.total.gross)}",
        f"{t('r_net')}: {money(rev.total.net)}",
    ]
    if week_spend:
        lines += [
            f"{t('r_spend')}: {money(spend)}",
            f"{t('r_after')}: {money(rev.total.net - spend)}",
        ]
    lines += [
        f"{t('r_subs')}: {subs.new:,} · {t('r_cancel')}: {subs.cancellations:,}",
        f"{t('r_downloads')}: {eng.downloads:,}",
    ]
    if reviews:
        lines.append(f"{t('r_reviews')}: {reviews:,}")
    net, net_before = week_rev.total.net, week_prev.total.net
    lines += ["", f"{t('r_week')} · {t('r_net')}: {money(net)}{change(net, net_before)}"]
    if week_spend:
        lines.append(f"{t('r_after')}: {money(week_rev.total.net - week_spend)}")
    names = app_names(db, ws.id)
    top = sorted(week_rev.by_app.items(), key=lambda i: i[1].net, reverse=True)[:5]
    if len(top) > 1:
        lines += ["", f"{t('r_apps')} ({t('r_week')}):"]
        lines += [f"• {names[a].name if a in names else a}: {money(x.net)}" for a, x in top]
    lines += ["", t("r_late")]
    return "\n".join(lines)


def send_due_reports(db: Session, ws: Workspace, now: datetime | None = None) -> int:
    """Send yesterday's report to every channel whose hour has come. Demo data is never reported."""
    if effective_plan(ws) != "pro":
        return 0
    now = now or workspace_now(ws)
    today = now.date()
    rows = db.scalars(
        select(MessageChannel).where(
            MessageChannel.workspace_id == ws.id,
            MessageChannel.daily_report.is_(True),
            MessageChannel.pending_code.is_(None),
        )
    ).all()
    due = [
        c
        for c in rows
        if now.hour >= c.report_hour and (c.last_report_on is None or c.last_report_on < today)
    ]
    if not due:
        return 0
    from app.repositories.metrics import make_scope

    if not _real(make_scope(db, ws.id, ws.currency)).providers:
        return 0
    text = daily_report(db, ws, today - timedelta(days=1))
    sent = 0
    for ch in due:
        sent += send_to(db, ch, text)
        ch.last_report_on = today  # also after a failure: one attempt a day, the error is shown
    db.commit()
    return sent
