"""Re-exports of the provider adapters (one module per platform)."""

from app.integrations.admob import AdMobAdapter
from app.integrations.app_store import AppStoreConnectAdapter
from app.integrations.apple_ads import AppleAdsAdapter
from app.integrations.google_ads import GoogleAdsAdapter
from app.integrations.google_play import GooglePlayConsoleAdapter
from app.integrations.mediation import AppLovinMaxAdapter, LevelPlayAdapter
from app.integrations.merchant import LemonSqueezyAdapter, PaddleAdapter
from app.integrations.meta_ads import MetaAdsAdapter
from app.integrations.revenuecat import RevenueCatAdapter
from app.integrations.stripe import StripeAdapter

__all__ = [
    "AdMobAdapter",
    "AppLovinMaxAdapter",
    "AppStoreConnectAdapter",
    "AppleAdsAdapter",
    "GoogleAdsAdapter",
    "GooglePlayConsoleAdapter",
    "LemonSqueezyAdapter",
    "LevelPlayAdapter",
    "MetaAdsAdapter",
    "PaddleAdapter",
    "RevenueCatAdapter",
    "StripeAdapter",
]
