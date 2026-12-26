"""Pydantic models for the REST API. Money is always integer minor units + currency code."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PlainSerializer, field_validator

Platform = Literal["ios", "android", "web", "macos", "windows"]
ConnectionStatus = Literal["demo", "connected", "not_connected", "error"]


def iso_timestamp(d: datetime) -> str:
    """Timestamps are stored as the server's naive local time; send them with their UTC offset so
    browsers in other time zones do not read them as their own local time."""
    return (d if d.tzinfo else d.astimezone()).isoformat()


# A datetime that serializes with its offset ("2026-12-16T11:35:35+00:00").
Timestamp = Annotated[datetime, PlainSerializer(iso_timestamp, return_type=str, when_used="json")]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------------------- settings
class NotificationPrefs(BaseModel):
    weekly_digest: bool = True
    revenue_anomalies: bool = True
    integration_errors: bool = True
    product_updates: bool = False
    # Live activity (bell, browser notification, alert channels)
    new_users: bool = True
    deleted_users: bool = True
    payments: bool = True
    metric_changes: bool = True
    sound: bool = True


class UserOut(ORM):
    id: int
    name: str
    email: str
    theme: Literal["dark", "light", "system"]
    notification_prefs: NotificationPrefs
    language: str | None = None
    # Operator of this installation (SUPERADMIN_EMAILS); filled in by /api/auth/*.
    is_superadmin: bool = False
    email_verified_at: Timestamp | None = None
    has_password: bool = True  # false: signs in with Google or Apple only


class UserUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    email: EmailStr | None = None
    theme: Literal["dark", "light", "system"] | None = None
    notification_prefs: NotificationPrefs | None = None
    language: str | None = Field(None, min_length=2, max_length=8, pattern=r"^[a-zA-Z-]+$")


class WorkspaceOut(ORM):
    id: int
    name: str
    timezone: str
    currency: str
    week_starts_on: Literal["monday", "sunday"]


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    timezone: str | None = Field(None, min_length=1, max_length=64)
    currency: str | None = Field(None, min_length=3, max_length=3)
    week_starts_on: Literal["monday", "sunday"] | None = None


# --------------------------------------------------------------------- auth
PASSWORD_MIN, PASSWORD_MAX = 10, 128


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)


class LoginIn(BaseModel):
    email: EmailStr
    # No minimum here: a wrong password must get the same answer whatever its length.
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(BaseModel):
    # Empty for an account that has no password yet; it then needs a recent sign-in instead.
    current_password: str = Field(default="", max_length=PASSWORD_MAX)
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)


class DeleteAccountIn(BaseModel):
    password: str = Field(default="", max_length=PASSWORD_MAX)  # empty: see ChangePasswordIn


class AuthProvidersOut(BaseModel):
    """Ways to sign in besides a password that this server has set up."""

    google: bool
    apple: bool


class MembershipOut(BaseModel):
    id: int
    name: str
    role: Literal["owner", "member"]


class AuthOut(BaseModel):
    """Who is signed in and which workspaces they can open. Never carries the session token."""

    user: UserOut
    workspaces: list[MembershipOut]


class CurrencyOut(BaseModel):
    code: str
    name: str
    symbol: str
    minor_unit: int
    supported: bool


class FeaturesOut(BaseModel):
    """Server-side capabilities, so the UI can explain what is configured."""

    email: bool
    # Password reset and verification links can be sent (SMTP and PUBLIC_URL are set).
    email_links: bool = False
    # The server has a Telegram bot; without it users connect their own.
    telegram_bot: bool = False
    ai_insights: bool
    scheduler: bool
    sync_interval_hours: int


class PlanOut(BaseModel):
    plan: str
    effective_plan: str
    plan_until: Timestamp | None
    features: list[str]
    pro_features: list[str]
    billing_configured: bool
    managed_by_server: bool
    has_subscription: bool
    # Free plan limits, also sent on Pro so the plan comparison can name them.
    free_app_limit: int
    free_history_days: int


class SettingsOut(BaseModel):
    user: UserOut
    workspace: WorkspaceOut
    currencies: list[CurrencyOut]
    features: FeaturesOut
    plan: PlanOut


# ------------------------------------------------------------- applications
class ApplicationBase(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    icon: str = Field("box", max_length=32)
    color: str = Field("#10b981", pattern=r"^#[0-9a-fA-F]{6}$")
    platforms: list[Platform] = Field(min_length=1)
    category: str = Field(min_length=1, max_length=40)
    bundle_id: str | None = Field(None, max_length=160)

    @field_validator("name", "category")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("platforms")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class ApplicationCreate(ApplicationBase):
    pass


class ApplicationUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    icon: str | None = Field(None, max_length=32)
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    platforms: list[Platform] | None = Field(None, min_length=1)
    category: str | None = Field(None, min_length=1, max_length=40)
    bundle_id: str | None = Field(None, max_length=160)


class ApplicationOut(BaseModel):
    id: int
    name: str
    icon: str
    color: str
    platforms: list[str]
    category: str
    bundle_id: str | None
    is_demo: bool
    created_by: str | None = None  # provider whose sync created the application
    connection_status: ConnectionStatus
    revenue_30d_minor: int
    active_subscriptions: int
    users: int = 0  # app users the SDK reported (not deleted)
    # The app's SDK has sent data. Users, Premium, Sources, Crashes… stay empty until it does.
    sdk_connected: bool = False
    # The app's admin connector is set up: DevPulse can show and manage its users, campaigns,
    # feedback and reports through the app's own backend.
    admin_connector: bool = False
    active_users_30d: int = 0
    # Not one of the applications the free plan includes: its figures are hidden (sent as 0).
    locked: bool = False
    currency: str
    created_at: Timestamp


# ------------------------------------------------------------- integrations
class CampaignOut(ORM):
    id: int
    application_id: int | None
    provider: str
    channel: str
    name: str
    is_demo: bool


class CampaignUpdate(BaseModel):
    application_id: int | None


class ManualSpendIn(BaseModel):
    """An amount spent on one day, or spread evenly over a range of days."""

    channel: str = Field(min_length=1, max_length=60)
    campaign: str = Field("", max_length=200)
    application_id: int | None = None
    start: date
    end: date
    amount_minor: int = Field(gt=0, le=10**12)
    currency: str = Field(min_length=3, max_length=3)
    impressions: int = Field(0, ge=0, le=10**12)
    clicks: int = Field(0, ge=0, le=10**12)
    installs: int = Field(0, ge=0, le=10**9)

    @field_validator("channel", "campaign")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class SpendImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)
    # Used for rows of a file without the matching column.
    channel: str = Field("", max_length=60)
    application_id: int | None = None
    currency: str = Field("USD", min_length=3, max_length=3)


class SpendImportOut(BaseModel):
    rows: int
    campaigns: int
    skipped: int
    errors: list[str] = []


class ReviewOut(ORM):
    id: int
    application_id: int
    provider: str
    rating: int
    title: str
    body: str
    author: str
    territory: str
    language: str
    app_version: str
    reviewed_at: Timestamp
    reply: str | None
    replied_at: Timestamp | None
    is_demo: bool


class ReviewsOut(BaseModel):
    total: int
    average: float | None
    counts: dict[str, int]  # "1".."5" -> reviews
    unanswered: int
    items: list[ReviewOut]


class ReviewReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=5970)


class ChannelOut(BaseModel):
    id: int
    kind: Literal["telegram", "slack", "discord"]
    label: str
    pending: bool
    connect_url: str | None = None
    code: str | None = None
    daily_report: bool
    alerts: bool
    report_hour: int
    last_report_on: date | None
    last_error: str | None


class ChannelIn(BaseModel):
    kind: Literal["telegram", "slack", "discord"]
    # Slack / Discord: the incoming webhook address. Telegram: the token of the user's own bot.
    secret: str = Field("", max_length=500)


class ChannelUpdate(BaseModel):
    daily_report: bool | None = None
    alerts: bool | None = None
    report_hour: int | None = Field(None, ge=0, le=23)


class CredentialFieldOut(BaseModel):
    key: str
    label: str
    secret: bool
    help: str
    multiline: bool = False
    optional: bool = False


class SyncRunOut(ORM):
    id: int
    started_at: Timestamp
    finished_at: Timestamp | None
    status: str
    records_received: int
    records_inserted: int
    duplicates_skipped: int
    is_demo: bool
    error: str | None = None


class AppLinkOut(BaseModel):
    id: int
    external_ref: str
    external_name: str
    application_id: int
    application_name: str
    # What this provider reported for the linked application in the last 30 days.
    revenue_30d_minor: int = 0
    active_subscriptions: int = 0
    downloads_30d: int = 0


class IntegrationOut(BaseModel):
    provider: str
    display_name: str
    description: str
    capabilities: list[str]
    docs_url: str
    status: ConnectionStatus
    live_supported: bool
    demo_supported: bool = True
    credential_fields: list[CredentialFieldOut]
    last_synced_at: Timestamp | None
    last_error: str | None
    last_sync: SyncRunOut | None
    has_credentials: bool = False
    # Non-secret credential values (IDs) so the form can show what is connected. Secrets are never returned.
    public_credentials: dict[str, str] = {}
    app_links: list[AppLinkOut] = []
    next_sync_at: Timestamp | None = None
    # AdMob, Google Ads: the server has a Google OAuth client, so the user can just "Sign in with Google".
    oauth_available: bool = False
    currency: str = "USD"


class ConnectBody(BaseModel):
    credentials: dict[str, str] = Field(min_length=1)


class AppLinkUpdate(BaseModel):
    application_id: int


# ---------------------------------------------------------------- analytics
class PeriodOut(BaseModel):
    preset: str
    start: date
    end: date
    previous_start: date
    previous_end: date
    granularity: Literal["day", "week", "month"]


class Kpi(BaseModel):
    key: str
    label: str
    unit: Literal["money", "count", "percent"]
    value: float | None
    previous: float | None
    change_pct: float | None = Field(description="Relative change; for percent units, change in points.")
    spark: list[float] = []


class SeriesPoint(BaseModel):
    bucket: date
    # None = no data: the bucket ends before the first synced day of the scope.
    values: dict[str, float | None]


class BreakdownItem(BaseModel):
    key: str
    label: str
    value: float
    previous: float | None = None
    share: float | None = None
    extra: dict[str, float | str | None] = {}


class DataStatus(BaseModel):
    has_data: bool
    is_demo: bool
    active_providers: list[str]
    data_start: date | None
    data_end: date | None


class AnalyticsResponse(BaseModel):
    period: PeriodOut
    currency: str
    status: DataStatus
    kpis: list[Kpi]
    # Application view only: App Store listing metrics, present once Analytics Reports arrive.
    store_kpis: list[Kpi] = []
    series: list[SeriesPoint] = []
    breakdowns: dict[str, list[BreakdownItem]]
    assumptions: list[str] = []


# ------------------------------------------------------------------ insights
class InsightParam(BaseModel):
    """A raw value the client formats in the user's locale."""

    type: Literal["money", "percent", "percent0", "change", "int", "text"]
    value: float | int | str


class InsightText(BaseModel):
    """Translation keys + raw parameters so clients can localise the English text."""

    title: str
    body: list[str]
    metric: str | None = None
    params: dict[str, InsightParam] = {}


class InsightOut(BaseModel):
    id: str
    severity: Literal["positive", "negative", "warning", "neutral"]
    category: Literal["revenue", "subscriptions", "advertising", "applications"]
    title: str
    body: str
    metric_label: str | None = None
    metric_value: str | None = None
    link: str | None = None
    i18n: InsightText | None = None


class InsightsResponse(BaseModel):
    period: PeriodOut
    generator: str
    generator_description: str
    ai: bool = False
    # Set when the AI provider failed and the rules engine answered instead.
    fallback_reason: str | None = None
    is_demo: bool
    insights: list[InsightOut]


# ------------------------------------------------------------- notifications
class NotificationOut(ORM):
    id: int
    kind: str
    title: str
    body: str
    template: str | None = None
    # Template parameters; for template "insight", the insight's InsightText (keys + raw values).
    params: dict[str, Any] | None = None
    link: str | None
    created_at: Timestamp
    read_at: Timestamp | None
