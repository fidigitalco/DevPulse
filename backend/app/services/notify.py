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
        "report_title": "DevPulse · {day}",
        "r_rev": "Revenue",
        "r_net": "Net revenue",
        "r_spend": "Ad spend",
        "r_after": "After ad spend",
        "r_subs": "New subscriptions",
        "r_cancel": "Cancellations",
        "r_downloads": "Downloads",
        "r_reviews": "New reviews",
        "r_week": "Last 7 days",
        "r_apps": "By app",
        "r_late": "Stores publish some figures one to three days late.",
        "ch_test": "DevPulse is connected. Daily reports and alerts will arrive here.",
        "ch_reply_ok": "Connected to DevPulse ✅",
        "reset_subject": "Reset your DevPulse password",
        "reset_body": "Hello,\n\nSomeone asked to reset the password of your DevPulse account. To choose a new one, open this link within an hour:\n\n{link}\n\nIf it was not you, ignore this e-mail: your password stays as it is.\n",
        "verify_subject": "Confirm your e-mail address",
        "verify_body": "Hello,\n\nConfirm that this address is yours by opening this link within three days:\n\n{link}\n\nIf you did not create a DevPulse account, ignore this e-mail.\n",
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
        "report_title": "DevPulse · {day}",
        "r_rev": "Gəlir",
        "r_net": "Xalis gəlir",
        "r_spend": "Reklam xərci",
        "r_after": "Reklam xərcindən sonra",
        "r_subs": "Yeni abunəliklər",
        "r_cancel": "Ləğv olunanlar",
        "r_downloads": "Yükləmələr",
        "r_reviews": "Yeni rəylər",
        "r_week": "Son 7 gün",
        "r_apps": "Tətbiqlər üzrə",
        "r_late": "Mağazalar bəzi rəqəmləri 1-3 gün gec dərc edir.",
        "ch_test": "DevPulse qoşuldu. Gündəlik hesabatlar və xəbərdarlıqlar bura gələcək.",
        "ch_reply_ok": "DevPulse qoşuldu ✅",
        "reset_subject": "DevPulse parolunuzu yeniləyin",
        "reset_body": "Salam!\n\nDevPulse hesabınızın parolunu yeniləmək üçün sorğu göndərilib. Yeni parol seçmək üçün bir saat ərzində bu keçidi açın:\n\n{link}\n\nBunu siz etməmisinizsə, məktuba məhəl qoymayın: parolunuz dəyişməyəcək.\n",
        "verify_subject": "E-poçt ünvanınızı təsdiqləyin",
        "verify_body": "Salam!\n\nBu ünvanın sizə aid olduğunu təsdiqləmək üçün üç gün ərzində bu keçidi açın:\n\n{link}\n\nDevPulse hesabı yaratmamısınızsa, məktuba məhəl qoymayın.\n",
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
        "report_title": "DevPulse · {day}",
        "r_rev": "Gelir",
        "r_net": "Net gelir",
        "r_spend": "Reklam harcaması",
        "r_after": "Reklam harcamasından sonra",
        "r_subs": "Yeni abonelikler",
        "r_cancel": "İptaller",
        "r_downloads": "İndirmeler",
        "r_reviews": "Yeni yorumlar",
        "r_week": "Son 7 gün",
        "r_apps": "Uygulamaya göre",
        "r_late": "Mağazalar bazı rakamları 1-3 gün gecikmeyle yayınlar.",
        "ch_test": "DevPulse bağlandı. Günlük raporlar ve uyarılar buraya gelecek.",
        "ch_reply_ok": "DevPulse bağlandı ✅",
        "reset_subject": "DevPulse şifrenizi sıfırlayın",
        "reset_body": "Merhaba,\n\nDevPulse hesabınızın şifresini sıfırlamak için bir istek aldık. Yeni bir şifre belirlemek için bir saat içinde bu bağlantıyı açın:\n\n{link}\n\nBu isteği siz göndermediyseniz e-postayı yok sayın: şifreniz değişmez.\n",
        "verify_subject": "E-posta adresinizi doğrulayın",
        "verify_body": "Merhaba,\n\nBu adresin size ait olduğunu doğrulamak için üç gün içinde bu bağlantıyı açın:\n\n{link}\n\nDevPulse hesabı oluşturmadıysanız bu e-postayı yok sayın.\n",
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
        "report_title": "DevPulse · {day}",
        "r_rev": "Доход",
        "r_net": "Чистый доход",
        "r_spend": "Расходы на рекламу",
        "r_after": "После расходов на рекламу",
        "r_subs": "Новые подписки",
        "r_cancel": "Отмены",
        "r_downloads": "Загрузки",
        "r_reviews": "Новые отзывы",
        "r_week": "Последние 7 дней",
        "r_apps": "По приложениям",
        "r_late": "Магазины публикуют часть данных с задержкой 1-3 дня.",
        "ch_test": "DevPulse подключён. Ежедневные отчёты и уведомления будут приходить сюда.",
        "ch_reply_ok": "DevPulse подключён ✅",
        "reset_subject": "Сброс пароля DevPulse",
        "reset_body": "Здравствуйте!\n\nПоступил запрос на сброс пароля вашей учётной записи DevPulse. Чтобы задать новый пароль, откройте эту ссылку в течение часа:\n\n{link}\n\nЕсли это были не вы, проигнорируйте письмо: пароль останется прежним.\n",
        "verify_subject": "Подтвердите адрес электронной почты",
        "verify_body": "Здравствуйте!\n\nЧтобы подтвердить, что это ваш адрес, откройте эту ссылку в течение трёх дней:\n\n{link}\n\nЕсли вы не создавали учётную запись DevPulse, проигнорируйте письмо.\n",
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


def _alert_channels(db: Session, workspace_id: int, subject_key: str, body_key: str, **kw) -> None:
    """The same alert in Telegram, Slack and Discord, in the owner's language."""
    from app.services.channels import send_alert  # local import: avoids a cycle

    user = _owner(db, workspace_id)
    if user is not None:
        send_alert(db, workspace_id, _t(user, subject_key, **kw), _t(user, body_key, **kw))


def send_integration_error(db: Session, workspace_id: int, provider: str, error: str) -> bool:
    _alert_channels(db, workspace_id, "error_subject", "error_body", provider=provider, error=error)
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
    owner = _owner(db, ws.id)
    rises = bool(((owner.notification_prefs if owner else None) or {}).get("metric_changes", True))
    for ins in RuleBasedInsightProvider().generate(ctx):
        positive = ins.severity == "positive"
        if not (ins.severity == "negative" or (positive and rises)):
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
        if positive:  # good news: in the app and in the channels, without the alert wording
            from app.services.channels import send_alert_text

            send_alert_text(db, ws.id, f"📈 {ins.title}\n{ins.body}")
            sent += 1
            continue
        _alert_channels(db, ws.id, "anomaly_subject", "anomaly_body", title=ins.title, body=ins.body)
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
