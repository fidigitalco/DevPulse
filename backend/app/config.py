from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables or a local .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./devpulse.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    seed_demo_data: bool = True
    insights_provider: str = "rules"
    # Optional: folder with the built frontend (frontend/dist). When set, the API also serves the web app,
    # so a single container/port hosts everything (used by the Docker image).
    static_dir: str = ""

    # --- credentials encryption (Fernet). Set DEVPULSE_SECRET_KEY in production; otherwise a key is
    # generated once and stored in SECRET_KEY_FILE (keep that file out of git and backups you share).
    devpulse_secret_key: str = ""
    secret_key_file: str = "./devpulse_secret.key"

    # --- background jobs (daily sync, FX refresh, e-mail digests). Run a single worker when enabled.
    scheduler_enabled: bool = True
    sync_interval_hours: int = 24
    initial_backfill_days: int = 90
    fx_refresh_enabled: bool = True

    # --- e-mail (optional; any SMTP server works, e.g. your mail provider's free tier)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_tls: bool = True  # STARTTLS on smtp_port; set SMTP_SSL=true for implicit TLS (port 465)
    smtp_ssl: bool = False

    # --- AI insights (optional, INSIGHTS_PROVIDER=anthropic)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    ai_cache_hours: int = 6

    # --- plans and billing. DEFAULT_PLAN=pro unlocks every module for every workspace (self-hosting).
    default_plan: str = "free"
    # Stripe Billing for the Pro plan (optional). Without these, plans are set with `app.cli plan`.
    billing_stripe_secret_key: str = ""
    billing_stripe_price_id: str = ""
    billing_stripe_webhook_secret: str = ""
    billing_stripe_price_id_yearly: str = ""  # optional second price, billed once a year
    # Shown on the payment page until Stripe is connected (then Stripe's own prices are shown).
    # In minor units (900 = 9.00); 0 hides the price.
    pro_price_monthly: int = 900
    pro_price_yearly: int = 7900
    pro_price_currency: str = "USD"
    # e.g. https://devpulse.example.com, for checkout return links and the links in e-mails. Password
    # reset and address verification need it: a link is never built from the request's own Host header.
    public_url: str = ""
    # What the free plan includes.
    free_app_limit: int = 2
    free_history_days: int = 30

    # --- "Sign in with Google" for AdMob (optional). An OAuth client ("Web application") from a Google
    # Cloud project with the AdMob API enabled. Its authorised redirect URI must be
    # <PUBLIC_URL>/api/integrations/admob/oauth/callback (and .../google_ads/... for Google Ads, with the
    # Google Ads API enabled too). Without it, users paste their own OAuth client.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.google_oauth_client_id and self.google_oauth_client_secret)

    # --- Signing in to DevPulse itself. Google uses the OAuth client above; its redirect URI is
    # <PUBLIC_URL>/api/auth/oauth/google/callback. Apple needs a Services ID (the client ID), a key with
    # "Sign in with Apple" and the return URL <PUBLIC_URL>/api/auth/oauth/apple/callback (HTTPS only).
    apple_client_id: str = ""
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""  # contents of the .p8 file; line breaks may be written as \n

    @property
    def google_login_configured(self) -> bool:
        return self.google_oauth_configured and bool(self.public_url)

    @property
    def apple_login_configured(self) -> bool:
        keys = (self.apple_client_id, self.apple_team_id, self.apple_key_id, self.apple_private_key)
        return all(keys) and self.public_url.startswith("https://")

    # --- Google Ads (optional): the developer token of your Google Ads manager account. With it (and the
    # OAuth client above) users sign in with Google; without it each user pastes their own token.
    google_ads_developer_token: str = ""

    # --- Telegram (optional): a bot that every workspace can use. Without it users paste their own
    # bot token from @BotFather.
    telegram_bot_token: str = ""

    # --- super admin: e-mail addresses (comma-separated) that see every account under /admin.
    superadmin_emails: str = ""

    @property
    def superadmin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.superadmin_emails.split(",") if e.strip()}

    # --- SDK data retention (days); the scheduler deletes older rows.
    log_retention_days: int = 30
    event_retention_days: int = 180
    crash_retention_days: int = 90

    @property
    def billing_configured(self) -> bool:
        return bool(self.billing_stripe_secret_key and self.billing_stripe_price_id)

    @property
    def email_links_configured(self) -> bool:
        """Links in e-mails (password reset, verification) can be sent."""
        return self.smtp_configured and bool(self.public_url)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and (self.smtp_from or self.smtp_user))

    # --- authentication
    # Send the session cookie only over HTTPS. Keep false for http://localhost, true in production.
    cookie_secure: bool = False
    session_ttl_days: int = 30  # absolute lifetime of a session
    session_idle_days: int = 7  # a session unused for this long expires
    allow_registration: bool = True
    # Serve the interactive API docs (/docs, /redoc, /openapi.json). Disable in production.
    docs_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
