import httpx

from app.integrations.base import (
    InvalidCredentials,
    LiveIntegrationUnavailable,
    ProviderAdapter,
    ProviderError,
)
from app.integrations.providers import (
    AdMobAdapter,
    AppleAdsAdapter,
    AppLovinMaxAdapter,
    AppStoreConnectAdapter,
    GoogleAdsAdapter,
    GooglePlayConsoleAdapter,
    LemonSqueezyAdapter,
    LevelPlayAdapter,
    MetaAdsAdapter,
    PaddleAdapter,
    RevenueCatAdapter,
    StripeAdapter,
)

# Display order on the Integrations page. Register new providers here.
REGISTRY: dict[str, ProviderAdapter] = {
    a.provider_id: a
    for a in (
        AppStoreConnectAdapter(),
        GooglePlayConsoleAdapter(),
        AdMobAdapter(),
        RevenueCatAdapter(),
        StripeAdapter(),
        PaddleAdapter(),
        LemonSqueezyAdapter(),
        AppleAdsAdapter(),
        GoogleAdsAdapter(),
        MetaAdsAdapter(),
        AppLovinMaxAdapter(),
        LevelPlayAdapter(),
    )
}


def get_adapter(provider_id: str) -> ProviderAdapter | None:
    return REGISTRY.get(provider_id)


def make_http_client() -> httpx.Client:
    """HTTP client used for provider APIs. Tests replace this with an httpx.MockTransport client."""
    return httpx.Client(timeout=httpx.Timeout(60.0, connect=15.0), headers={"User-Agent": "DevPulse/0.2"})


__all__ = [
    "REGISTRY",
    "get_adapter",
    "make_http_client",
    "InvalidCredentials",
    "LiveIntegrationUnavailable",
    "ProviderAdapter",
    "ProviderError",
]
