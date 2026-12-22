"""E-mail notifications: integration errors, revenue anomalies and the weekly digest.

Any SMTP server works (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM). When SMTP is
not configured nothing is sent and in-app notifications still appear. Each e-mail respects the
owner's notification preferences and is written in the owner's interface language when a
template exists (en, az, tr, ru), otherwise in English.
"""

import logging
import smtplib
import ssl
from datetime import date, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Notification, User, Workspace
from app.plans import effective_plan

log = logging.getLogger(__name__)

T: dict[str, dict[str, str]] = {
    "en": {
        "error_subject": "{provider} sync failed",
        "error_body": "DevPulse could not sync {provider}.\n\nReason: {error}\n\nOpen Integrations to check the credentials.",
        "anomaly_subject": "Revenue alert: {title}",
        "anomaly_body": "{title}\n\n{body}\n\nPeriod: last 7 days compared with the 7 days before.",
        "digest_subject": "Your DevPulse week: {revenue} revenue",
        "digest_body": "Last 7 days ({start} – {end})\n\nRevenue: {revenue} ({change})\nNet proceeds: {net}\nActive subscriptions: {subs}\nAd earnings: {ads}\n",
        "test_subject": "DevPulse test e-mail",
        "test_body": "E-mail notifications are configured correctly.",
        "footer": "\n—\nDevPulse · change e-mail preferences in Settings → Notifications.",
    },
    "az": {
        "error_subject": "{provider} sinxronizasiyası alınmadı",
        "error_body": "DevPulse {provider} məlumatlarını sinxronlaşdıra bilmədi.\n\nSəbəb: {error}\n\nGiriş məlumatlarını yoxlamaq üçün İnteqrasiyalar bölməsini açın.",
        "anomaly_subject": "Gəlir xəbərdarlığı: {title}",
        "anomaly_body": "{title}\n\n{body}\n\nDövr: son 7 gün, əvvəlki 7 günlə müqayisədə.",
        "digest_subject": "DevPulse həftəniz: {revenue} gəlir",
        "digest_body": "Son 7 gün ({start} – {end})\n\nGəlir: {revenue} ({change})\nXalis gəlir: {net}\nAktiv abunəliklər: {subs}\nReklam gəliri: {ads}\n",
        "test_subject": "DevPulse test məktubu",
        "test_body": "E-poçt bildirişləri düzgün qurulub.",
        "footer": "\n—\nDevPulse · e-poçt seçimlərini Ayarlar → Bildirişlər bölməsində dəyişin.",
    },
    "tr": {
        "error_subject": "{provider} senkronizasyonu başarısız",
        "error_body": "DevPulse {provider} verilerini senkronize edemedi.\n\nNeden: {error}\n\nKimlik bilgilerini kontrol etmek için Entegrasyonlar sayfasını açın.",
        "anomaly_subject": "Gelir uyarısı: {title}",
        "anomaly_body": "{title}\n\n{body}\n\nDönem: son 7 gün, önceki 7 günle karşılaştırıldı.",
        "digest_subject": "DevPulse haftanız: {revenue} gelir",
        "digest_body": "Son 7 gün ({start} – {end})\n\nGelir: {revenue} ({change})\nNet hasılat: {net}\nAktif abonelikler: {subs}\nReklam geliri: {ads}\n",
        "test_subject": "DevPulse test e-postası",
        "test_body": "E-posta bildirimleri doğru yapılandırıldı.",
        "footer": "\n—\nDevPulse · e-posta tercihlerini Ayarlar → Bildirimler bölümünden değiştirin.",
    },
    "ru": {
        "error_subject": "Ошибка синхронизации {provider}",
        "error_body": "DevPulse не удалось синхронизировать {provider}.\n\nПричина: {error}\n\nОткройте «Интеграции», чтобы проверить учётные данные.",
        "anomaly_subject": "Уведомление о доходе: {title}",
        "anomaly_body": "{title}\n\n{body}\n\nПериод: последние 7 дней по сравнению с предыдущими 7 днями.",
        "digest_subject": "Ваша неделя в DevPulse: доход {revenue}",
        "digest_body": "Последние 7 дней ({start} – {end})\n\nДоход: {revenue} ({change})\nЧистая выручка: {net}\nАктивные подписки: {subs}\nДоход от рекламы: {ads}\n",
        "test_subject": "Тестовое письмо DevPulse",
        "test_body": "Уведомления по электронной почте настроены правильно.",
        "footer": "\n—\nDevPulse · настройки писем: Настройки → Уведомления.",
    },
}


class EmailNotConfigured(RuntimeError):
    pass


def _lang(user: User) -> str:
    code = (user.language or "en").split("-")[0].lower()
    return code if code in T else "en"


def _t(user: User, key: str, **kw) -> str:
    return T[_lang(user)][key].format(**kw)


def send_email(to: str, subject: str, body: str) -> None:
    cfg = get_settings()
    if not cfg.smtp_configured:
        raise EmailNotConfigured("SMTP is not configured (set SMTP_HOST and SMTP_FROM).")
    msg = EmailMessage()
    msg["From"] = cfg.smtp_from or cfg.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    ctx = ssl.create_default_context()
    if cfg.smtp_ssl:
        server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, context=ctx, timeout=30)
    else:
        server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30)
    with server:
        if cfg.smtp_tls and not cfg.smtp_ssl:
            server.starttls(context=ctx)
        if cfg.smtp_user:
            server.login(cfg.smtp_user, cfg.smtp_password)
        server.send_message(msg)


def _owner(db: Session, workspace_id: int) -> User | None:
    ws = db.get(Workspace, workspace_id)
    return db.get(User, ws.owner_id) if ws else None


def _send_to_owner(db: Session, workspace_id: int, pref: str, subject_key: str, body_key: str, **kw) -> bool:
    user = _owner(db, workspace_id)
    if user is None or not get_settings().smtp_configured:
        return False
    if not (user.notification_prefs or {}).get(pref, True):
        return False
    try:
        send_email(user.email, _t(user, subject_key, **kw), _t(user, body_key, **kw) + _t(user, "footer"))
        return True
    except (OSError, smtplib.SMTPException) as e:
        log.warning("e-mail to workspace %s failed: %s", workspace_id, e)
        return False


def send_integration_error(db: Session, workspace_id: int, provider: str, error: str) -> bool:
    return _send_to_owner(
        db, workspace_id, "integration_errors", "error_subject", "error_body", provider=provider, error=error
    )


def send_test(db: Session, workspace_id: int, user: User | None = None) -> str:
    """Send a test e-mail to ``user`` (the signed-in user), or to the workspace owner."""
    user = user or _owner(db, workspace_id)
    if user is None:
        raise EmailNotConfigured("No workspace owner.")
    send_email(user.email, _t(user, "test_subject"), _t(user, "test_body") + _t(user, "footer"))
    return user.email


# --------------------------------------------------------- anomalies & digest
def _money(minor: int, currency: str) -> str:
    from app.currency import minor_unit

    return f"{minor / 10 ** minor_unit(currency):,.2f} {currency}"


def _week_context(db: Session, ws: Workspace, today: date):
    from app.insights import InsightContext
    from app.periods import Period
    from app.repositories.metrics import app_names, make_scope
    from app.services import analytics as svc

    p = Period(today - timedelta(days=7), today - timedelta(days=1))
    prev = p.previous()
    scope = make_scope(db, ws.id, ws.currency)
    ctx = InsightContext(
        period=p,
        revenue=svc.load_revenue(db, scope, p),
        revenue_prev=svc.load_revenue(db, scope, prev),
        subs=svc.load_subscriptions(db, scope, p),
        subs_prev=svc.load_subscriptions(db, scope, prev),
        ads=svc.load_ads(db, scope, p),
        ads_prev=svc.load_ads(db, scope, prev),
        app_names={k: v.name for k, v in app_names(db, ws.id).items()},
        currency=ws.currency,
    )
    return scope, ctx


def check_anomalies(db: Session, ws: Workspace, today: date | None = None) -> int:
    """After a live sync: notify about negative insights once per insight per week."""
    from app.insights.rules import RuleBasedInsightProvider

    today = today or date.today()
    if effective_plan(ws) != "pro":
        return 0  # insights are part of Pro
    scope, ctx = _week_context(db, ws, today)
    if scope.is_demo or not scope.providers:
        return 0  # never alert on demo data
    week = today.isocalendar()
    sent = 0
    for ins in RuleBasedInsightProvider().generate(ctx):
        if ins.severity != "negative":
            continue
        key = f"{ins.id}:{week.year}-W{week.week:02d}"
        link = f"/?alert={key}"
        exists = db.scalar(
            select(Notification.id).where(
                Notification.workspace_id == ws.id, Notification.kind == "insight", Notification.link == link
            )
        )
        if exists:
            continue
        # The English text is kept for e-mail; the app translates from the insight's keys and raw values.
        db.add(
            Notification(
                workspace_id=ws.id,
                kind="insight",
                template="insight" if ins.i18n else None,
                params=ins.i18n.model_dump() if ins.i18n else None,
                title=ins.title[:160],
                body=ins.body,
                link=link,
                created_at=datetime.now(),
            )
        )
        _send_to_owner(
            db, ws.id, "revenue_anomalies", "anomaly_subject", "anomaly_body", title=ins.title, body=ins.body
        )
        sent += 1
    db.commit()
    return sent


def send_weekly_digest(db: Session, ws: Workspace, today: date | None = None, force: bool = False) -> bool:
    today = today or date.today()
    user = db.get(User, ws.owner_id)
    if user is None:
        return False
    if effective_plan(ws) != "pro":
        return False  # the digest covers every application, which is part of Pro
    if not force and (today.weekday() != 0 or user.last_digest_on == today):
        return False
    _scope, ctx = _week_context(db, ws, today)
    rev, prev = ctx.revenue.total, ctx.revenue_prev.total
    change = f"{(rev.gross - prev.gross) / prev.gross * 100:+,.1f}%" if prev.gross else "—"
    ok = _send_to_owner(
        db,
        ws.id,
        "weekly_digest",
        "digest_subject",
        "digest_body",
        revenue=_money(rev.gross, ws.currency),
        change=change,
        net=_money(rev.net, ws.currency),
        subs=f"{ctx.subs.active_end:,}",
        ads=_money(ctx.ads.earnings, ws.currency),
        start=ctx.period.start.isoformat(),
        end=ctx.period.end.isoformat(),
    )
    if ok:
        user.last_digest_on = today
        db.commit()
    return ok
