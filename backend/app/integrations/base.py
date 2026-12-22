"""Provider adapter contract.

Every external platform gets one adapter class. An adapter turns a provider's API responses
into the normalized records below; the sync service (``app.services.sync``) is the only place
that writes them to the database, and the ingestion service de-duplicates revenue.

Adapters receive decrypted credentials and an ``httpx.Client`` from the sync service and never
store anything themselves. Credentials never reach the frontend.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import TYPE_CHECKING, Literal

import httpx

if TYPE_CHECKING:
    from app.currency import Converter

Capability = Literal["revenue", "subscriptions", "advertising", "app_analytics", "ad_spend", "reviews"]


class LiveIntegrationUnavailable(NotImplementedError):
    """Raised when a live API call is attempted on an adapter that is not implemented."""


class ProviderError(RuntimeError):
    """A provider rejected a request or returned something unusable. The message is user-facing."""


class InvalidCredentials(ProviderError):
    pass


@dataclass(frozen=True)
class CredentialField:
    key: str
    label: str
    secret: bool
    help: str
    multiline: bool = False
    optional: bool = False


@dataclass(frozen=True)
class NormalizedRevenue:
    application_ref: str
    store: str
    kind: Literal["subscription", "purchase", "refund"]
    transaction_ref: str  # canonical store transaction id, used for de-duplication
    occurred_on: date
    amount_minor: int
    fee_minor: int
    currency: str


@dataclass(frozen=True)
class NormalizedSubscriptionDay:
    application_ref: str
    day: date
    active: int
    new: int
    cancellations: int
    mrr_minor: int
    currency: str


@dataclass(frozen=True)
class NormalizedAdDay:
    application_ref: str
    day: date
    impressions: int
    clicks: int
    earnings_minor: int
    currency: str
    # Mediation platforms (AppLovin MAX, LevelPlay): the network that paid. AdMob's share is left out
    # when AdMob itself is connected, because AdMob reports the same money.
    network: str = ""


@dataclass(frozen=True)
class NormalizedSpendDay:
    campaign_ref: str
    day: date
    spend_minor: int
    currency: str
    impressions: int = 0
    clicks: int = 0
    installs: int = 0


@dataclass(frozen=True)
class CampaignInfo:
    name: str
    # Store id of the promoted app: Apple ID or package name.
    store_ref: str | None = None


@dataclass(frozen=True)
class NormalizedReview:
    application_ref: str
    external_id: str
    rating: int
    reviewed_at: datetime
    title: str = ""
    body: str = ""
    author: str = ""
    territory: str = ""
    language: str = ""
    app_version: str = ""
    reply: str | None = None
    replied_at: datetime | None = None


@dataclass(frozen=True)
class NormalizedAnalyticsDay:
    application_ref: str
    day: date
    downloads: int = 0
    active_users: int = 0
    sessions: int = 0
    new_customers: int = 0
    impressions: int = 0  # App Store product impressions (not ad impressions)
    page_views: int = 0  # product page views
    redownloads: int = 0


@dataclass(frozen=True)
class AppInfo:
    name: str
    platforms: tuple[str, ...] = ()
    bundle_id: str | None = None
    # Other store identifiers (App Store Apple ID, …) used to match the same app across providers.
    store_ids: tuple[str, ...] = ()


@dataclass
class FetchResult:
    revenue: list[NormalizedRevenue] = field(default_factory=list)
    subscriptions: list[NormalizedSubscriptionDay] = field(default_factory=list)
    ads: list[NormalizedAdDay] = field(default_factory=list)
    analytics: list[NormalizedAnalyticsDay] = field(default_factory=list)
    spend: list[NormalizedSpendDay] = field(default_factory=list)
    campaigns: dict[str, CampaignInfo] = field(default_factory=dict)  # campaign_ref -> name, app
    reviews: list[NormalizedReview] = field(default_factory=list)
    # application_ref -> how to name / match the application in DevPulse
    apps: dict[str, AppInfo] = field(default_factory=dict)
    # Provisional revenue to delete before inserting: (transaction_ref prefix, first day, last day).
    # Used when final figures replace estimates (Google Play earnings replacing sales reports).
    supersede: list[tuple[str, date, date]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # Adapter state the sync service may use to refine the result (Google Play: subscription charges).
    context: dict = field(default_factory=dict)


class ProviderAdapter(ABC):
    provider_id: str
    display_name: str
    description: str
    capabilities: tuple[Capability, ...]
    credential_fields: tuple[CredentialField, ...]
    docs_url: str
    # Stores whose transactions this provider reports. Used to explain overlap between
    # providers (RevenueCat re-reports App Store / Google Play / Stripe transactions).
    reports_stores: tuple[str, ...] = ()
    live_supported: bool = True
    # Days the first sync loads when more than the default (``initial_backfill_days``) is cheap.
    initial_backfill_days: int | None = None
    # Whether the demo workspace has sample data for this provider.
    demo_supported: bool = True

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        """Keep known fields, strip whitespace, require non-optional ones."""
        out: dict[str, str] = {}
        for f in self.credential_fields:
            v = (credentials.get(f.key) or "").strip()
            if not v and not f.optional:
                raise InvalidCredentials(f"{f.label} is required.")
            if v:
                out[f.key] = v
        return out

    @abstractmethod
    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        """Make a cheap authenticated request; raise InvalidCredentials / ProviderError."""

    @abstractmethod
    def fetch(
        self,
        credentials: dict[str, str],
        start: date,
        end: date,
        http: httpx.Client,
        fx: "Converter | None" = None,
    ) -> FetchResult:
        """Fetch normalized data for [start, end]. ``fx`` converts between currencies when an adapter must.

        Subscription days may contain several rows for the same (application_ref, day) in different
        currencies; the sync service merges them.
        """

    def reply_to_review(
        self, credentials: dict[str, str], http: httpx.Client, store_ref: str, review_id: str, text: str
    ) -> None:
        """Publish the developer's answer to a store review ("reviews" capability)."""
        raise LiveIntegrationUnavailable(f"{self.display_name} reviews cannot be answered here.")


def to_minor(amount: float | str | None, currency: str) -> int:
    """A provider's decimal amount in the currency's minor units (cents; yen have none)."""
    from app.currency import minor_unit

    try:
        value = Decimal(str(amount if amount not in (None, "") else 0))
    except InvalidOperation:
        return 0
    return int((value * 10 ** minor_unit(currency)).to_integral_value(rounding=ROUND_HALF_UP))


def raise_for_provider(resp: httpx.Response, name: str) -> None:
    """Turn HTTP errors into user-facing messages without echoing credentials."""
    if resp.status_code < 400:
        return
    detail = ""
    try:
        body = resp.json()
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            detail = err.get("message") or err.get("status") or ""
        elif isinstance(err, str):
            detail = body.get("error_description") or body.get("message") or err
        elif isinstance(body, dict):
            detail = body.get("message") or ""
            errors = body.get("errors")
            if not detail and isinstance(errors, list) and errors:
                detail = errors[0].get("detail") or errors[0].get("title") or ""
    except ValueError:
        pass
    detail = str(detail)[:300]
    if resp.status_code in (401, 403):
        raise InvalidCredentials(f"{name} rejected the credentials ({resp.status_code}). {detail}".strip())
    raise ProviderError(f"{name} returned HTTP {resp.status_code}. {detail}".strip())
