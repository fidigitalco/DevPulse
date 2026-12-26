"""Live sync: credentials → provider API → normalized records → database.

``connect`` validates and encrypts credentials; ``run_live_sync`` decrypts them, calls the adapter
for a date window and writes the result:

* revenue through ``ingestion.ingest_revenue`` (de-duplicated by canonical transaction id);
* subscription / ad / analytics days upserted per (application, provider, day);
* provider app identifiers mapped to applications through ``AppLink`` (bundle id / package
  name match, otherwise a new application is created; users can re-link on the Integrations page).

Window: the first sync backfills ``INITIAL_BACKFILL_DAYS``; later syncs re-read the last three
days before the previous sync, because stores revise recent days.
"""

import logging
import re
import threading
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.currency import Converter
from app.integrations import REGISTRY, make_http_client
from app.integrations.base import AppInfo, FetchResult, InvalidCredentials, ProviderError
from app.models import (
    AdCampaign,
    AdMetric,
    AdSpend,
    Application,
    AppLink,
    AppUser,
    DailyAnalytics,
    Feedback,
    Integration,
    IntegrationCredential,
    Notification,
    RevenueRecord,
    StoreReview,
    SubscriptionSnapshot,
    SyncRun,
)
from app.security import CredentialDecryptError, decrypt_credentials, encrypt_credentials
from app.services import activity
from app.services.ingestion import IngestStats, ingest_revenue
from app.services.store_names import better_name, fill_store_names

log = logging.getLogger(__name__)
REVISION_DAYS = 3
DAILY_FIELDS = (
    "downloads",
    "active_users",
    "sessions",
    "new_customers",
    "impressions",
    "page_views",
    "redownloads",
)
# Platforms of an application created by a provider that does not name them per app.
PROVIDER_PLATFORMS = {
    "app_store_connect": ("ios",),
    "google_play_console": ("android",),
    "admob": ("ios", "android"),
    "stripe": ("web",),
    "paddle": ("web",),
    "lemon_squeezy": ("web",),
    "applovin_max": ("ios", "android"),
    "levelplay": ("ios", "android"),
}
WEB_PROVIDERS = ("stripe", "paddle", "lemon_squeezy")
MEDIATION = ("applovin_max", "levelplay")
PALETTE = ["#10b981", "#6366f1", "#f59e0b", "#ec4899", "#0ea5e9", "#8b5cf6", "#ef4444", "#14b8a6"]


class SyncError(RuntimeError):
    pass


# ---------------------------------------------------------------- credentials
def store_credentials(db: Session, integration: Integration, creds: dict[str, str]) -> None:
    adapter = REGISTRY[integration.provider]
    public = {f.key: creds[f.key] for f in adapter.credential_fields if not f.secret and f.key in creds}
    row = integration.credential
    if row is None:
        row = IntegrationCredential(integration_id=integration.id)
        db.add(row)
        integration.credential = row
    row.ciphertext = encrypt_credentials(creds)
    row.public = public
    row.updated_at = datetime.now()


def load_credentials(integration: Integration) -> dict[str, str]:
    if integration.credential is None:
        raise SyncError("No credentials are stored for this integration.")
    return decrypt_credentials(integration.credential.ciphertext)


def purge_demo_data(db: Session, workspace_id: int, provider: str) -> None:
    """A live connection replaces the provider's demo records."""
    for model in (RevenueRecord, SubscriptionSnapshot, AdMetric, DailyAnalytics, AdCampaign, StoreReview):
        db.execute(
            delete(model).where(
                model.workspace_id == workspace_id, model.provider == provider, model.is_demo.is_(True)
            )
        )


def connect(
    db: Session, integration: Integration, raw: dict[str, str], http: httpx.Client | None = None
) -> None:
    """Validate credentials against the provider and store them encrypted. Raises InvalidCredentials."""
    adapter = REGISTRY[integration.provider]
    creds = adapter.clean_credentials(raw)
    own = http is None
    http = http or make_http_client()
    try:
        adapter.validate_credentials(creds, http)
    except httpx.HTTPError as e:
        raise ProviderError(f"Could not reach {adapter.display_name}: {type(e).__name__}") from e
    finally:
        if own:
            http.close()
    store_credentials(db, integration, creds)
    purge_demo_data(db, integration.workspace_id, integration.provider)
    _reread_mediation(db, integration)
    integration.status = "connected"
    integration.last_error = None
    integration.last_synced_at = None


def disconnect(db: Session, integration: Integration) -> None:
    """Forget credentials. Stored records stay but are excluded from reports while disconnected."""
    if integration.credential is not None:
        db.delete(integration.credential)
        integration.credential = None
        _reread_mediation(db, integration)
    integration.status = "not_connected"
    integration.last_error = None


def _admob_is_live(db: Session, workspace_id: int) -> bool:
    return bool(
        db.scalar(
            select(Integration.id).where(
                Integration.workspace_id == workspace_id,
                Integration.provider == "admob",
                Integration.status.in_(("connected", "error")),
            )
        )
    )


def _reread_mediation(db: Session, integration: Integration) -> None:
    """Whether AppLovin MAX and LevelPlay count AdMob's money depends on AdMob being connected, so
    connecting or disconnecting it makes them read their whole window again."""
    if integration.provider == "admob":
        db.execute(
            update(Integration)
            .where(
                Integration.workspace_id == integration.workspace_id,
                Integration.provider.in_(MEDIATION),
                Integration.status.in_(("connected", "error")),
            )
            .values(backfill_requested=True, last_synced_at=None)
        )


# ------------------------------------------------------------------- app links
def _name_tokens(name: str) -> frozenset[str]:
    """Lower-case words of a name, splitting camelCase.

    "Cash Sort: Money Sort Puzzle" -> {cash, sort, money, puzzle}; "CashSortPuzzle" -> {cash, sort, puzzle}.
    """
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name or "")
    return frozenset(t for t in re.split(r"[^0-9a-z]+", spaced.lower()) if t)


def _same_name(a: str, b: str) -> bool:
    ta, tb = _name_tokens(a), _name_tokens(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return len(small) >= 2 and small <= big


def _ids(info: AppInfo) -> set[str]:
    return {x for x in (info.bundle_id, *info.store_ids) if x}


def find_matching_app(
    db: Session, workspace_id: int, info: AppInfo, exclude: int | None = None
) -> Application | None:
    """An existing (non-demo) application that is the same app: store ids first, then the name.

    A name only matches when exactly one application has it (ignoring case, punctuation and
    extra words such as "Cash Sort: Money Sort Puzzle" ↔ "CashSortPuzzle")."""
    apps = [
        a
        for a in db.scalars(
            select(Application).where(
                Application.workspace_id == workspace_id, Application.is_demo.is_(False)
            )
        )
        if a.id != exclude
    ]
    ids = _ids(info)
    if ids:
        for a in apps:
            if ids & {x for x in (a.bundle_id, *(a.store_ids or [])) if x}:
                return a
    exact = [a for a in apps if a.name.strip().lower() == info.name[:80].strip().lower()]
    if len(exact) == 1:
        return exact[0]
    similar = [a for a in apps if _same_name(a.name, info.name)]
    return similar[0] if len(similar) == 1 else None


def _stray_web(db: Session, app: Application, provider: str) -> bool:
    """Whether "web" on a store app is only the placeholder an older sync gave it.

    Earlier syncs gave apps they created ``["web"]`` when the provider named no platform (AdMob
    before it reported one), and the store platforms were added next to it later. It is stray
    when the app was made by a store sync (or looks untouched), nothing web feeds it (no Stripe
    link, no web SDK users) and the reporting provider is not a web one."""
    if provider in WEB_PROVIDERS or "web" not in (app.platforms or []):
        return False
    if not {"ios", "android"} & set(app.platforms or []):
        return False
    if app.created_by in WEB_PROVIDERS or (app.created_by is None and app.category != "Uncategorized"):
        return False
    stripe_link = db.scalar(
        select(AppLink.id)
        .join(Integration, Integration.id == AppLink.integration_id)
        .where(AppLink.application_id == app.id, Integration.provider.in_(WEB_PROVIDERS))
        .limit(1)
    )
    if stripe_link is not None:
        return False
    web_user = db.scalar(
        select(AppUser.id).where(AppUser.application_id == app.id, AppUser.platform == "web").limit(1)
    )
    return web_user is None


def _remember_ids(app: Application, info: AppInfo, db: Session | None = None, provider: str = "") -> None:
    """Keep the store ids, platforms and title a provider reports on the application it is linked to."""
    if info.bundle_id and not app.bundle_id:
        app.bundle_id = info.bundle_id
    # Created under a package name ("com.droplio.game") but this provider knows the title.
    title = better_name(app.name, info.name, app)
    if title:
        app.name = title
    known = list(app.store_ids or [])
    extra = [x for x in _ids(info) if x not in known and x != app.bundle_id]
    if extra:
        app.store_ids = known + extra
    platforms = list(app.platforms or [])
    if info.platforms:
        if app.created_by and platforms == ["web"]:
            platforms = []  # placeholder given when the creating provider named no platform
        platforms += [p for p in info.platforms if p not in platforms]
        if db is not None and "web" not in info.platforms and _stray_web(db, app, provider):
            platforms = [p for p in platforms if p != "web"]
        if platforms != app.platforms:
            app.platforms = platforms


def _resolve_app(
    db: Session, integration: Integration, ref: str, info: AppInfo, cache: dict[str, int]
) -> int:
    if ref in cache:
        return cache[ref]
    link = db.scalar(
        select(AppLink).where(AppLink.integration_id == integration.id, AppLink.external_ref == ref)
    )
    if link is None:
        try:
            with db.begin_nested():
                link = _create_link(db, integration, ref, info)
        except IntegrityError:
            # Another sync (e.g. the CLI next to the server) linked the same app first: use its link.
            link = db.scalar(
                select(AppLink).where(AppLink.integration_id == integration.id, AppLink.external_ref == ref)
            )
            if link is None:
                raise
    # Also right after linking: a lost link can be re-created on the duplicate it once fed.
    _merge_duplicate(db, integration, link, info)
    app = db.get(Application, link.application_id)
    if app is not None:
        _remember_ids(app, info, db, integration.provider)
    cache[ref] = link.application_id
    return link.application_id


def _sync_created(db: Session, app: Application, provider: str) -> bool:
    """Whether this provider's sync created the application.

    ``created_by`` says so; applications whose creator was not recorded (created before it was,
    or whose link was lost) count when they look untouched: "Uncategorized", no SDK key, no admin
    connector and no live data from any other provider."""
    if app.created_by:
        return app.created_by == provider
    if app.category != "Uncategorized" or app.ingest_key or app.actions_url or app.is_demo:
        return False
    for model in (RevenueRecord, SubscriptionSnapshot, AdMetric, DailyAnalytics):
        other = db.scalar(
            select(model.id).where(model.application_id == app.id, model.provider != provider).limit(1)
        )
        if other is not None:
            return False
    return True


def _merge_duplicate(db: Session, integration: Integration, link: AppLink, info: AppInfo) -> None:
    """Fold an application this provider created earlier into the existing app it duplicates.

    Only applications created by this provider's sync, fed by this link alone and without SDK
    users are merged, so nothing the user set up by hand is touched."""
    app = db.get(Application, link.application_id)
    if app is None or not _sync_created(db, app, integration.provider):
        return
    other_links = db.scalar(
        select(func.count())
        .select_from(AppLink)
        .where(AppLink.application_id == app.id, AppLink.id != link.id)
    )
    users = db.scalar(select(func.count()).select_from(AppUser).where(AppUser.application_id == app.id))
    if other_links or users:
        return
    target = find_matching_app(db, integration.workspace_id, info, exclude=app.id)
    if target is None:
        app.created_by = app.created_by or integration.provider
        return
    try:
        with db.begin_nested():
            move_link(db, integration, link, target.id)
            # Feedback sent to the duplicate would otherwise be deleted with it (or, with foreign
            # keys off, linger unseen while the sidebar still counts it).
            db.execute(
                update(Feedback).where(Feedback.application_id == app.id).values(application_id=target.id)
            )
            db.flush()
            db.delete(app)
            db.flush()
    except IntegrityError:
        log.warning("could not merge application %s into %s", app.id, target.id)


def move_link(db: Session, integration: Integration, link: AppLink, target_id: int) -> None:
    """Attach a provider app to another application. When it was the only provider app on its old
    application, its records move too; otherwise they stay and new syncs use the new application."""
    old = link.application_id
    if old == target_id:
        return
    others = db.scalar(
        select(AppLink.id).where(
            AppLink.integration_id == integration.id, AppLink.application_id == old, AppLink.id != link.id
        )
    )
    if others is None:
        for model in (RevenueRecord, SubscriptionSnapshot, AdMetric, DailyAnalytics, StoreReview):
            db.execute(
                update(model)
                .where(model.application_id == old, model.provider == integration.provider)
                .values(application_id=target_id)
            )
    link.application_id = target_id


def _create_link(db: Session, integration: Integration, ref: str, info: AppInfo) -> AppLink:
    app = find_matching_app(db, integration.workspace_id, info)
    if app is None:
        count = len(
            db.scalars(
                select(Application.id).where(Application.workspace_id == integration.workspace_id)
            ).all()
        )
        app = Application(
            workspace_id=integration.workspace_id,
            name=info.name[:80] or ref,
            icon="box",
            color=PALETTE[count % len(PALETTE)],
            platforms=list(info.platforms) or list(PROVIDER_PLATFORMS.get(integration.provider, ("web",))),
            category="Uncategorized",
            bundle_id=info.bundle_id,
            store_ids=[x for x in info.store_ids if x != info.bundle_id],
            created_by=integration.provider,
            is_demo=False,
        )
        db.add(app)
        db.flush()
    link = AppLink(
        integration_id=integration.id,
        external_ref=ref,
        external_name=info.name[:160],
        application_id=app.id,
    )
    db.add(link)
    db.flush()
    return link


# ------------------------------------------------------------------ write path
def _merge_subscriptions(db: Session, rows, app_of) -> list[dict]:
    """One snapshot per (app, day); MRR in the currency with the most subscribers."""
    groups = defaultdict(list)
    for s in rows:
        groups[(app_of(s.application_ref), s.day)].append(s)
    fx_cache: dict[str, Converter] = {}
    out = []
    for (app_id, day), items in groups.items():
        by_cur: dict[str, int] = defaultdict(int)
        for s in items:
            by_cur[s.currency] += s.active or 1
        cur = max(by_cur, key=by_cur.get)
        fx = fx_cache.setdefault(cur, Converter(db, cur))
        out.append(
            dict(
                application_id=app_id,
                day=day,
                active=sum(s.active for s in items),
                new=sum(s.new for s in items),
                cancellations=sum(s.cancellations for s in items),
                mrr_minor=sum(fx.convert(s.mrr_minor, s.currency, day) for s in items),
                currency=cur,
            )
        )
    return out


def _upsert_days(db: Session, model, ws_id: int, provider: str, rows: list[dict]) -> None:
    if not rows:
        return
    by_app = defaultdict(set)
    for r in rows:
        by_app[r["application_id"]].add(r["day"])
    for app_id, days in by_app.items():
        db.execute(
            delete(model).where(
                model.application_id == app_id, model.provider == provider, model.day.in_(days)
            )
        )
    db.execute(
        model.__table__.insert(),
        [{**r, "workspace_id": ws_id, "provider": provider, "is_demo": False} for r in rows],
    )


def _apply_sdk_renewals(db: Session, result: FetchResult, app_of) -> None:
    """Google Play: charges that Android SDK users' store premium end days show to be subscriptions.

    Play reports do not always say which products are subscriptions; an app that reports
    ``premium.until`` through the SDK does (see ``google_play.apply_sdk_renewals``)."""
    from app.integrations.google_play import apply_sdk_renewals  # local: provider-specific

    refs = {c.ref for c in result.context.get("gp_purchases") or ()}
    expiries: dict[str, list[date]] = {}
    for ref in refs:
        ends = db.scalars(
            select(AppUser.premium_until).where(
                AppUser.application_id == app_of(ref),
                AppUser.platform == "android",
                AppUser.premium_source == "store",
                AppUser.premium_until.is_not(None),
                AppUser.is_demo.is_(False),
            )
        ).all()
        expiries[ref] = [e.date() for e in ends]
    apply_sdk_renewals(result, expiries)


def write_spend(db: Session, integration: Integration, result: FetchResult) -> int:
    """Store campaigns and what they cost. A campaign is linked to the application whose store id it
    promotes; when none matches it stays unassigned (no application is created for an ad account)
    until the user picks one or the app appears."""
    C = AdCampaign
    known = {
        c.external_id: c
        for c in db.scalars(
            select(C).where(C.workspace_id == integration.workspace_id, C.provider == integration.provider)
        )
    }
    spent = {s.campaign_ref for s in result.spend}
    for ref, info in result.campaigns.items():
        row = known.get(ref)
        if row is None:
            if ref not in spent:
                continue  # never ran in this window: nothing to show
            row = known[ref] = C(
                workspace_id=integration.workspace_id,
                provider=integration.provider,
                channel=REGISTRY[integration.provider].display_name,
                external_id=ref,
                name=info.name[:200],
                is_demo=False,
            )
            db.add(row)
        row.name = info.name[:200]
        row.store_ref = info.store_ref or row.store_ref
    apps_by_store: dict[str, int | None] = {}
    for row in known.values():  # also the ones without news: their app may have been added since
        if row.store_ref and not row.assigned_by_user:
            if row.store_ref not in apps_by_store:
                app = find_app_by_store_id(db, integration.workspace_id, row.store_ref)
                apps_by_store[row.store_ref] = app.id if app else None
            row.application_id = apps_by_store[row.store_ref] or row.application_id
    db.flush()
    days: dict[tuple[int, date], dict] = {}
    for s in result.spend:
        key = (known[s.campaign_ref].id, s.day)
        row = days.setdefault(
            key,
            dict(
                workspace_id=integration.workspace_id,
                campaign_id=key[0],
                day=s.day,
                spend_minor=0,
                currency=s.currency,
                impressions=0,
                clicks=0,
                installs=0,
            ),
        )
        for f in ("spend_minor", "impressions", "clicks", "installs"):
            row[f] += getattr(s, f)
    replace_spend_days(db, list(days.values()))
    return len(days)


def find_app_by_store_id(db: Session, workspace_id: int, store_id: str) -> Application | None:
    for a in db.scalars(select(Application).where(Application.workspace_id == workspace_id)):
        if store_id in (a.bundle_id, *(a.store_ids or [])):
            return a
    return None


def replace_spend_days(db: Session, rows: list[dict]) -> None:
    """Write campaign days, replacing the ones already stored, so reading a day again never adds up."""
    by_campaign = defaultdict(set)
    for r in rows:
        by_campaign[r["campaign_id"]].add(r["day"])
    for cid, days in by_campaign.items():
        db.execute(delete(AdSpend).where(AdSpend.campaign_id == cid, AdSpend.day.in_(days)))
    if rows:
        db.execute(AdSpend.__table__.insert(), rows)


def write_reviews(db: Session, integration: Integration, result: FetchResult, app_of) -> int:
    """Insert new reviews and update edited ones (a customer can change the text and the rating)."""
    if not result.reviews:
        return 0
    ids = [r.external_id for r in result.reviews]
    known: dict[str, StoreReview] = {}
    for i in range(0, len(ids), 500):
        for row in db.scalars(
            select(StoreReview).where(
                StoreReview.workspace_id == integration.workspace_id,
                StoreReview.provider == integration.provider,
                StoreReview.external_id.in_(ids[i : i + 500]),
            )
        ):
            known[row.external_id] = row
    for r in result.reviews:
        row = known.get(r.external_id)
        if row is None:
            row = known[r.external_id] = StoreReview(
                workspace_id=integration.workspace_id,
                provider=integration.provider,
                external_id=r.external_id,
                is_demo=False,
            )
            db.add(row)
        row.application_id = app_of(r.application_ref)
        row.store_ref = r.application_ref
        row.rating, row.body, row.reviewed_at = r.rating, r.body, r.reviewed_at
        row.title, row.author = r.title[:300], r.author[:160]
        row.territory, row.language = r.territory[:8], r.language[:16]
        row.app_version = r.app_version[:60]
        row.reply, row.replied_at = r.reply, r.replied_at
    db.flush()
    return len(result.reviews)


def write_result(db: Session, integration: Integration, result: FetchResult) -> IngestStats:
    ws_id, provider = integration.workspace_id, integration.provider
    cache: dict[str, int] = {}

    def app_of(ref: str) -> int:
        return _resolve_app(db, integration, ref, result.apps.get(ref) or AppInfo(ref), cache)

    if provider == "google_play_console":
        _apply_sdk_renewals(db, result, app_of)
    for prefix, first, last in result.supersede:
        db.execute(
            delete(RevenueRecord).where(
                RevenueRecord.workspace_id == ws_id,
                RevenueRecord.provider == provider,
                RevenueRecord.transaction_ref.like(f"{prefix}%"),
                RevenueRecord.occurred_on >= first,
                RevenueRecord.occurred_on <= last,
            )
        )
    stats = ingest_revenue(
        db,
        ws_id,
        provider,
        [
            dict(
                application_id=app_of(r.application_ref),
                store=r.store,
                kind=r.kind,
                transaction_ref=r.transaction_ref,
                occurred_on=r.occurred_on,
                amount_minor=r.amount_minor,
                fee_minor=r.fee_minor,
                currency=r.currency,
            )
            for r in result.revenue
        ],
        is_demo=False,
    )
    _upsert_days(
        db, SubscriptionSnapshot, ws_id, provider, _merge_subscriptions(db, result.subscriptions, app_of)
    )
    ads: dict[tuple, dict] = {}
    skip_admob = provider in MEDIATION and _admob_is_live(db, ws_id)
    if skip_admob and any(a.network == "admob" for a in result.ads):
        # A day AdMob alone paid must not keep an earlier total that still contained AdMob.
        result.ads = [
            replace(a, impressions=0, clicks=0, earnings_minor=0) if a.network == "admob" else a
            for a in result.ads
        ]
    for a in result.ads:
        key = (app_of(a.application_ref), a.day)
        row = ads.setdefault(
            key,
            dict(
                application_id=key[0],
                day=a.day,
                impressions=0,
                clicks=0,
                earnings_minor=0,
                currency=a.currency,
            ),
        )
        row["impressions"] += a.impressions
        row["clicks"] += a.clicks
        row["earnings_minor"] += a.earnings_minor
    _upsert_days(db, AdMetric, ws_id, provider, list(ads.values()))
    daily: dict[tuple, dict] = {}
    for d in result.analytics:
        key = (app_of(d.application_ref), d.day)
        row = daily.setdefault(
            key,
            dict(application_id=key[0], day=d.day, **dict.fromkeys(DAILY_FIELDS, 0)),
        )
        for f in DAILY_FIELDS:
            row[f] += getattr(d, f)
    _upsert_days(db, DailyAnalytics, ws_id, provider, list(daily.values()))
    for ref in result.apps:
        app_of(ref)  # make apps without data in this window visible too
    days = len(result.subscriptions) + len(result.ads) + len(result.analytics)
    days += write_spend(db, integration, result) if result.campaigns else 0
    days += write_reviews(db, integration, result, app_of)
    stats.received = len(result.revenue) + days
    stats.inserted += days
    return stats


def sync_window(integration: Integration, today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    last_ok = next((r for r in integration.sync_runs if r.status == "succeeded" and not r.is_demo), None)
    if last_ok is None or integration.backfill_requested:
        adapter = REGISTRY.get(integration.provider)
        days = max(get_settings().initial_backfill_days, getattr(adapter, "initial_backfill_days", None) or 0)
        return today - timedelta(days=days - 1), today
    return min(last_ok.started_at.date(), today) - timedelta(days=REVISION_DAYS), today


class SyncInProgress(Exception):
    """A sync of this integration is already running in this process."""


_running: set[int] = set()
_running_lock = threading.Lock()


@contextmanager
def _exclusive(integration_id: int):
    """Allow one sync per integration at a time (first sync after connecting, "Sync now", scheduler)."""
    with _running_lock:
        if integration_id in _running:
            raise SyncInProgress
        _running.add(integration_id)
    try:
        yield
    finally:
        with _running_lock:
            _running.discard(integration_id)


def run_live_sync(db: Session, integration: Integration, http: httpx.Client | None = None) -> SyncRun:
    """Sync one connected integration. Never raises for provider errors: they are recorded on the run.

    Raises SyncInProgress if the same integration is already being synced.
    """
    with _exclusive(integration.id):
        return _run_live_sync(db, integration, http)


def _run_live_sync(db: Session, integration: Integration, http: httpx.Client | None) -> SyncRun:
    adapter = REGISTRY[integration.provider]
    started = datetime.now()
    start, end = sync_window(integration)
    run = SyncRun(integration_id=integration.id, started_at=started, status="failed", is_demo=False)
    own = http is None
    http = http or make_http_client()
    try:
        creds = load_credentials(integration)
        result = adapter.fetch(creds, start, end, http, fx=Converter(db, "USD"))
        # The first sync brings history, not news: payments are announced from the second one on.
        announce = integration.last_synced_at is not None
        before = (
            activity.revenue_snapshot(db, integration.workspace_id, integration.provider) if announce else {}
        )
        stats = write_result(db, integration, result)
        if announce:
            after = activity.revenue_snapshot(db, integration.workspace_id, integration.provider)
            activity.announce_payments(db, integration.workspace_id, before, after)
        try:
            with db.begin_nested():
                fill_store_names(db, integration.workspace_id, http)
        except Exception:  # noqa: BLE001 - names are cosmetic; the sync itself succeeded
            log.warning("could not fill store names", exc_info=True)
        run.status = "succeeded"
        run.records_received, run.records_inserted, run.duplicates_skipped = (
            stats.received,
            stats.inserted,
            stats.duplicates,
        )
        integration.status = "connected"
        integration.last_error = None
        integration.backfill_requested = False
        integration.last_synced_at = datetime.now()
    except (ProviderError, SyncError, CredentialDecryptError) as e:
        db.rollback()
        run.error = str(e)[:1000]
    except httpx.HTTPError as e:
        db.rollback()
        run.error = f"Could not reach {adapter.display_name}: {type(e).__name__}"
    except Exception as e:  # noqa: BLE001 - recorded for the user, details in the server log
        db.rollback()
        log.exception("sync failed for %s", integration.provider)
        run.error = f"Unexpected error while syncing {adapter.display_name} ({type(e).__name__})."
    finally:
        if own:
            http.close()
    run.finished_at = datetime.now()
    db.add(run)
    if run.status == "failed":
        was_ok = integration.status != "error"
        integration.status = "error"
        integration.last_error = run.error
        if isinstance(run.error, str) and was_ok:
            _failure_notification(db, integration, run.error)
    db.commit()
    db.refresh(integration)
    return run


def _failure_notification(db: Session, integration: Integration, error: str) -> None:
    name = REGISTRY[integration.provider].display_name
    db.add(
        Notification(
            workspace_id=integration.workspace_id,
            kind="sync",
            template="sync_failed",
            params={"provider": name, "error": error[:300]},
            title=f"{name} sync failed",
            body=error[:500],
            link="/integrations",
            created_at=datetime.now(),
        )
    )
    from app.services.notify import send_integration_error  # local import: avoids a cycle

    send_integration_error(db, integration.workspace_id, name, error)


def due_integrations(db: Session, now: datetime | None = None) -> list[Integration]:
    now = now or datetime.now()
    interval = timedelta(hours=get_settings().sync_interval_hours)
    rows = db.scalars(select(Integration).where(Integration.status.in_(("connected", "error")))).all()
    return [
        i
        for i in rows
        if i.credential is not None and (i.last_synced_at is None or now - i.last_synced_at >= interval)
    ]


def sync_all_due(db: Session) -> list[SyncRun]:
    runs = []
    for integration in due_integrations(db):
        # Retry failing integrations at most once per interval: use the last run time, not last success.
        last = integration.sync_runs[0] if integration.sync_runs else None
        if (
            integration.status == "error"
            and last
            and datetime.now() - last.started_at < timedelta(hours=get_settings().sync_interval_hours)
        ):
            continue
        try:
            runs.append(run_live_sync(db, integration))
        except SyncInProgress:
            continue
    return runs


__all__ = [
    "InvalidCredentials",
    "SyncInProgress",
    "connect",
    "disconnect",
    "due_integrations",
    "run_live_sync",
    "sync_all_due",
]
