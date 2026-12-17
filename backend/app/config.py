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
    # In minor units (1900 = 19.00); 0 hides the price.
    pro_price_monthly: int = 0
    pro_price_yearly: int = 0
    pro_price_currency: str = "USD"
    public_url: str = ""  # e.g. https://devpulse.example.com, for checkout return links

    # --- "Sign in with Google" for AdMob (optional). An OAuth client ("Web application") from a Google
    # Cloud project with the AdMob API enabled. Its authorised redirect URI must be
    # <PUBLIC_URL>/api/integrations/admob/oauth/callback. Without it, users paste their own OAuth client.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.google_oauth_client_id and self.google_oauth_client_secret)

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
