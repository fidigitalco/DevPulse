"""Database schema.

Monetary amounts are stored as integers in the currency's *minor unit* (cents for USD)
to avoid floating point rounding. Every metric row carries ``is_demo`` so demo data can
never be confused with data synced from a real account.
"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    theme: Mapped[str] = mapped_column(String(16), default="dark")  # dark | light | system
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)
    # scrypt hash (see app.auth.passwords). Null for accounts without a password: they sign in
    # with Google or Apple, or (the single pre-authentication demo user) not at all.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)  # UI language, used for e-mails
    last_digest_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # When the owner of the address proved it (opened the link sent to it); null = not yet.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    week_starts_on: Mapped[str] = mapped_column(String(10), default="monday")
    # Day the demo metrics were last regenerated so that the demo window ends today.
    demo_refreshed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # free | pro (see app.plans). plan_until: end of the paid period, null = no end date.
    plan: Mapped[str] = mapped_column(String(16), default="free", server_default="free")
    plan_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class WorkspaceMember(Base):
    """Grants a user access to a workspace. Authorization is decided only by membership."""

    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="member")  # owner | member
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AuthSession(Base):
    """A signed-in session. Only the SHA-256 hash of the token is stored, never the token itself."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    last_used_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserToken(Base):
    """A single-use link sent by e-mail (password reset, address verification). Only its hash is stored."""

    __tablename__ = "user_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # reset | verify
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # The address the link was sent to: a link is void once the account's address changes.
    email: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserIdentity(Base):
    """A Google or Apple account that opens this DevPulse account."""

    __tablename__ = "user_identities"
    __table_args__ = (UniqueConstraint("provider", "subject", name="uq_user_identities_provider_subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))  # google | apple
    # The provider's permanent id of the person; their address can change, this does not.
    subject: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    icon: Mapped[str] = mapped_column(String(32), default="box")
    color: Mapped[str] = mapped_column(String(9), default="#10b981")
    platforms: Mapped[list] = mapped_column(JSON, default=list)  # ["ios", "android", "web"]
    category: Mapped[str] = mapped_column(String(40), default="Utilities")
    bundle_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # Other store identifiers (App Store Apple ID, AdMob-linked store id) matched across providers.
    store_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Provider whose sync created the application (None: added by the user or demo).
    created_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # Parameters the demo generator uses for this app; null for user-created apps.
    demo_profile: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Write-only key the app's SDK sends with ingest requests. Not a secret (it ships inside the
    # app), it only allows adding users, events, crashes, logs and feedback to this application.
    ingest_key: Mapped[str | None] = mapped_column(String(48), unique=True, index=True, nullable=True)
    # Firebase Cloud Messaging service account, encrypted (app.security). push_project: its project id.
    push_credential: Mapped[str | None] = mapped_column(Text, nullable=True)
    push_project: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # App actions: the app's own endpoint that carries out what an admin does in DevPulse
    # (block, delete, grant Pro, send a notification). The secret signs every request (HMAC),
    # stored encrypted (app.security). See app.services.app_actions.
    actions_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    actions_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Integration(Base):
    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("workspace_id", "provider"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    # not_connected | demo | connected | error
    status: Mapped[str] = mapped_column(String(20), default="not_connected")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Re-read the full initial backfill window on the next sync (set when parsing changes).
    backfill_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    sync_runs: Mapped[list["SyncRun"]] = relationship(
        back_populates="integration", cascade="all, delete-orphan", order_by="SyncRun.id.desc()"
    )
    credential: Mapped["IntegrationCredential | None"] = relationship(
        back_populates="integration", cascade="all, delete-orphan", uselist=False
    )
    app_links: Mapped[list["AppLink"]] = relationship(
        back_populates="integration", cascade="all, delete-orphan", order_by="AppLink.id"
    )


class IntegrationCredential(Base):
    """Encrypted credentials for a live integration. ``public`` holds the non-secret fields only."""

    __tablename__ = "integration_credentials"

    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(
        ForeignKey("integrations.id", ondelete="CASCADE"), unique=True
    )
    ciphertext: Mapped[str] = mapped_column(Text)
    public: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime)

    integration: Mapped[Integration] = relationship(back_populates="credential")


class AppLink(Base):
    """Maps a provider's app identifier (SKU, package name, AdMob app id, …) to an application."""

    __tablename__ = "app_links"
    __table_args__ = (UniqueConstraint("integration_id", "external_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    external_ref: Mapped[str] = mapped_column(String(200))
    external_name: Mapped[str] = mapped_column(String(160), default="")
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))

    integration: Mapped[Integration] = relationship(back_populates="app_links")


class FxRate(Base):
    """Daily reference rate: units of ``currency`` per 1 EUR (ECB convention)."""

    __tablename__ = "fx_rates"
    __table_args__ = (UniqueConstraint("day", "currency"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(3))
    per_eur: Mapped[float] = mapped_column(Float)


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="succeeded")  # succeeded | failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    records_received: Mapped[int] = mapped_column(Integer, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, default=0)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)

    integration: Mapped[Integration] = relationship(back_populates="sync_runs")


class RevenueRecord(Base):
    """A store-level revenue transaction (or a daily settlement batch for demo data).

    ``transaction_ref`` is the *canonical* identifier of the underlying store
    transaction. It is unique per workspace, so the same purchase reported by two
    integrations (e.g. App Store Connect and RevenueCat) can only be stored once.
    """

    __tablename__ = "revenue_records"
    __table_args__ = (
        UniqueConstraint("workspace_id", "transaction_ref", name="uq_revenue_txn"),
        Index("ix_revenue_ws_day", "workspace_id", "occurred_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(40))  # integration that reported the record
    store: Mapped[str] = mapped_column(String(20))  # app_store | google_play | stripe | paddle | …
    kind: Mapped[str] = mapped_column(String(20))  # subscription | purchase | refund
    transaction_ref: Mapped[str] = mapped_column(String(160))
    occurred_on: Mapped[date] = mapped_column(Date)
    amount_minor: Mapped[int] = mapped_column(BigInteger)  # always positive; refunds are deductions
    fee_minor: Mapped[int] = mapped_column(BigInteger, default=0)  # negative on refunds (fee returned)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class SubscriptionSnapshot(Base):
    __tablename__ = "subscription_snapshots"
    __table_args__ = (
        UniqueConstraint("application_id", "provider", "day"),
        Index("ix_subs_ws_day", "workspace_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    active: Mapped[int] = mapped_column(Integer)  # active subscriptions at end of day
    new: Mapped[int] = mapped_column(Integer)
    cancellations: Mapped[int] = mapped_column(Integer)
    mrr_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AdMetric(Base):
    __tablename__ = "ad_metrics"
    __table_args__ = (
        UniqueConstraint("application_id", "provider", "day"),
        Index("ix_ads_ws_day", "workspace_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(40), default="admob")
    day: Mapped[date] = mapped_column(Date)
    impressions: Mapped[int] = mapped_column(BigInteger)
    clicks: Mapped[int] = mapped_column(BigInteger)
    earnings_minor: Mapped[int] = mapped_column(BigInteger)  # already net of the ad network's share
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class DailyAnalytics(Base):
    __tablename__ = "daily_analytics"
    __table_args__ = (
        UniqueConstraint("application_id", "provider", "day"),
        Index("ix_daily_ws_day", "workspace_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    downloads: Mapped[int] = mapped_column(Integer, default=0)
    active_users: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    new_customers: Mapped[int] = mapped_column(Integer, default=0)  # first-time paying users
    # App Store Analytics Reports (store listing, not ads)
    impressions: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    page_views: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    redownloads: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AdCampaign(Base):
    """A paid campaign that brings users to an app: read from an ad platform, or added by hand.

    ``application_id`` is null while nobody knows which app it promotes. ``assigned_by_user``
    keeps a choice made in the app from being replaced by what a later sync reports.
    """

    __tablename__ = "ad_campaigns"
    __table_args__ = (UniqueConstraint("workspace_id", "provider", "external_id", name="uq_ad_campaign"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), index=True, nullable=True
    )
    provider: Mapped[str] = mapped_column(String(40))  # apple_ads | google_ads | meta_ads | manual
    channel: Mapped[str] = mapped_column(String(60))  # shown name: "Apple Ads", "TikTok", "Influencer"…
    external_id: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(200))
    # Store id of the promoted app as the platform reports it, matched to an application.
    store_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)
    assigned_by_user: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AdSpend(Base):
    """What one campaign cost on one day."""

    __tablename__ = "ad_spend"
    __table_args__ = (
        UniqueConstraint("campaign_id", "day", name="uq_ad_spend_day"),
        Index("ix_ad_spend_ws_day", "workspace_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    campaign_id: Mapped[int] = mapped_column(ForeignKey("ad_campaigns.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    spend_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    impressions: Mapped[int] = mapped_column(BigInteger, default=0)
    clicks: Mapped[int] = mapped_column(BigInteger, default=0)
    installs: Mapped[int] = mapped_column(Integer, default=0)  # installs / conversions the platform reports


class StoreReview(Base):
    """A public store review. Google Play only serves the last week, so reviews are kept here."""

    __tablename__ = "store_reviews"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider", "external_id", name="uq_store_review"),
        Index("ix_reviews_ws_day", "workspace_id", "reviewed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    # The app's id at the store, needed to answer a Google Play review (package name).
    store_ref: Mapped[str] = mapped_column(String(200), default="")
    external_id: Mapped[str] = mapped_column(String(200))
    rating: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(160), default="")
    territory: Mapped[str] = mapped_column(String(8), default="")  # country (App Store)
    language: Mapped[str] = mapped_column(String(16), default="")  # reviewer language (Google Play)
    app_version: Mapped[str] = mapped_column(String(60), default="")
    reviewed_at: Mapped[datetime] = mapped_column(DateTime)
    reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class MessageChannel(Base):
    """Where DevPulse sends the daily report and alerts: a Telegram chat, Slack or Discord."""

    __tablename__ = "message_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # telegram | slack | discord
    label: Mapped[str] = mapped_column(String(120), default="")
    ciphertext: Mapped[str] = mapped_column(Text)  # bot token and chat id, or the webhook URL
    # Telegram: waits for /start with this code before it knows the chat. Null = ready to send.
    pending_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    daily_report: Mapped[bool] = mapped_column(Boolean, default=True)
    alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    report_hour: Mapped[int] = mapped_column(Integer, default=9)  # in the workspace's time zone
    last_report_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # sync | insight | system
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, default="")
    # Translation template id (e.g. "welcome") and its parameters; title/body keep the English text.
    template: Mapped[str | None] = mapped_column(String(40), nullable=True)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    link: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# --------------------------------------------------------------------------- audience (SDK data)
class AppUser(Base):
    """An end user of one of the workspace's apps, as reported by the DevPulse SDK."""

    __tablename__ = "app_users"
    __table_args__ = (
        UniqueConstraint("application_id", "external_id", name="uq_app_user"),
        Index("ix_app_users_ws_seen", "workspace_id", "last_seen_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(128))  # the app's own user id (or a device id)
    email: Mapped[str] = mapped_column(String(255), default="")
    name: Mapped[str] = mapped_column(String(160), default="")
    platform: Mapped[str] = mapped_column(String(16), default="unknown")  # ios | android | web | unknown
    auth_provider: Mapped[str] = mapped_column(String(32), default="")
    app_version: Mapped[str] = mapped_column(String(40), default="")
    device: Mapped[str] = mapped_column(String(120), default="")
    country: Mapped[str] = mapped_column(String(2), default="")
    language: Mapped[str] = mapped_column(String(12), default="")
    source: Mapped[str] = mapped_column(String(64), default="")  # acquisition: instagram, store, …
    campaign: Mapped[str] = mapped_column(String(120), default="")
    premium: Mapped[bool] = mapped_column(Boolean, default=False)
    premium_source: Mapped[str] = mapped_column(String(16), default="")  # store | grant | trial
    premium_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Has been Pro at some point (trial, grant or subscription), for the "never Pro" audience.
    ever_premium: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Blocked in the app (cannot sign in). Reported by the app, or set by an app action.
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    properties: Mapped[dict] = mapped_column(JSON, default=dict)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)
    # Set when the app reports the account was deleted; personal fields are cleared then.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    delete_reason: Mapped[str] = mapped_column(String(32), default="")
    delete_note: Mapped[str] = mapped_column(String(500), default="")
    # Who deleted the account: "self" (the person), "admin" (the app's admin or DevPulse), "merge".
    delete_source: Mapped[str] = mapped_column(String(16), default="", server_default="")
    # Where: ios | android | web | page (a delete page) | admin | devpulse.
    delete_via: Mapped[str] = mapped_column(String(16), default="", server_default="")
    deleted_by: Mapped[str] = mapped_column(String(160), default="", server_default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AppUserDay(Base):
    """A day on which an app user was active (any SDK call), for daily active users and returns.

    Kept separately from events because many apps only call identify and never send events."""

    __tablename__ = "app_user_days"
    __table_args__ = (
        UniqueConstraint("app_user_id", "day"),
        Index("ix_app_user_days_app_day", "application_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    app_user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)


class AppEvent(Base):
    __tablename__ = "app_events"
    __table_args__ = (Index("ix_app_events_app_time", "application_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    app_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(64))
    platform: Mapped[str] = mapped_column(String(16), default="")
    properties: Mapped[dict] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class CrashGroup(Base):
    """Crashes with the same fingerprint (exception type + top stack frames) grouped together."""

    __tablename__ = "crash_groups"
    __table_args__ = (UniqueConstraint("application_id", "fingerprint", name="uq_crash_group"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    platform: Mapped[str] = mapped_column(String(16), default="")
    last_version: Mapped[str] = mapped_column(String(40), default="")
    occurrences: Mapped[int] = mapped_column(Integer, default=0)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    events: Mapped[list["CrashEvent"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="CrashEvent.id.desc()"
    )


class CrashEvent(Base):
    __tablename__ = "crash_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("crash_groups.id", ondelete="CASCADE"), index=True)
    app_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    message: Mapped[str] = mapped_column(Text)
    stack_trace: Mapped[str] = mapped_column(Text, default="")
    platform: Mapped[str] = mapped_column(String(16), default="")
    app_version: Mapped[str] = mapped_column(String(40), default="")
    device: Mapped[str] = mapped_column(String(120), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime)

    group: Mapped[CrashGroup] = relationship(back_populates="events")


class LogEntry(Base):
    __tablename__ = "log_entries"
    __table_args__ = (Index("ix_logs_ws_time", "workspace_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    app_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    level: Mapped[str] = mapped_column(String(10), default="info")  # debug | info | warning | error
    message: Mapped[str] = mapped_column(Text)
    context: Mapped[str] = mapped_column(String(200), default="")  # screen, endpoint, module
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    platform: Mapped[str] = mapped_column(String(16), default="")
    app_version: Mapped[str] = mapped_column(String(40), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    app_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(255), default="")
    # bug | idea | question | praise | other
    category: Mapped[str] = mapped_column(String(16), default="other")
    message: Mapped[str] = mapped_column(Text)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1..5
    status: Mapped[str] = mapped_column(String(16), default="new")  # new | in_progress | resolved
    platform: Mapped[str] = mapped_column(String(16), default="")
    app_version: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class PushDevice(Base):
    """A push token (FCM registration token) the SDK registered for an app user."""

    __tablename__ = "push_devices"
    __table_args__ = (UniqueConstraint("application_id", "token", name="uq_push_token"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    app_user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(16), default="")
    token: Mapped[str] = mapped_column(String(512))
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class PushCampaign(Base):
    __tablename__ = "push_campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(500))
    target: Mapped[str] = mapped_column(String(16))  # all | premium | free | inactive | user
    target_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    recipients: Mapped[int] = mapped_column(Integer, default=0)  # users matched
    delivered: Mapped[int] = mapped_column(Integer, default=0)  # tokens FCM accepted
    failed: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="sent")  # sent | failed | demo
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


# ------------------------------------------------------------------------- tracked links
class TrackedLink(Base):
    """A short link (/go/<slug>) to share anywhere. Clicks are counted, the visitor is sent to the
    right store, and the user who then opens the app is credited to the link's source/campaign."""

    __tablename__ = "tracked_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    slug: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(64))
    campaign: Mapped[str] = mapped_column(String(120), default="")
    ios_url: Mapped[str] = mapped_column(String(500), default="")
    android_url: Mapped[str] = mapped_column(String(500), default="")
    web_url: Mapped[str] = mapped_column(String(500), default="")
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class LinkClick(Base):
    """One click on a tracked link. ``ip_hash`` (salted, never the IP) matches the click to the
    first app open from the same network shortly after, for platforms without an install referrer."""

    __tablename__ = "link_clicks"
    __table_args__ = (Index("ix_link_clicks_app_ip", "application_id", "ip_hash", "clicked_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    link_id: Mapped[int] = mapped_column(ForeignKey("tracked_links.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    platform: Mapped[str] = mapped_column(String(16), default="")
    ip_hash: Mapped[str] = mapped_column(String(64), default="")
    clicked_at: Mapped[datetime] = mapped_column(DateTime)
    app_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
