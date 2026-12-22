"""RevenueCat (API v2): current subscription metrics for a project.

RevenueCat's overview endpoint returns *current* values (active subscriptions, MRR, new
customers in the last 28 days). DevPulse stores one snapshot per sync, so subscription
history builds up from the day the integration is connected; earlier history is not
available through the public API.

Revenue is not imported from RevenueCat: the stores (App Store Connect, Google Play, Stripe)
report the same transactions with their exact fees. For an application that has RevenueCat
snapshots, store-native subscription snapshots are ignored so subscribers are not counted twice
(link the RevenueCat project to the same application on the Integrations page).
"""

import re
from datetime import date

import httpx

from app.integrations.base import (
    AppInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedSubscriptionDay,
    ProviderAdapter,
    ProviderError,
    raise_for_provider,
)

API = "https://api.revenuecat.com/v2"
PUBLIC_KEY_PREFIXES = ("appl_", "goog_", "amzn_", "strp_", "rcb_", "test_")


def normalize_project_id(value: str) -> str:
    """Accept the ID, or a dashboard URL that contains it (…/projects/1a2b3c4d/…)."""
    v = value.strip()
    m = re.search(r"/projects/([A-Za-z0-9]+)", v)
    if m:
        v = m.group(1)
    if re.fullmatch(r"[0-9a-f]{6,12}", v):
        v = "proj" + v  # the dashboard URL shows the ID without its "proj" prefix
    return v


class RevenueCatAdapter(ProviderAdapter):
    provider_id = "revenuecat"
    display_name = "RevenueCat"
    description = "Cross-platform subscription metrics: active subscriptions and MRR."
    capabilities = ("subscriptions",)
    reports_stores = ("app_store", "google_play", "stripe")
    docs_url = "https://www.revenuecat.com/docs/api-v2"
    credential_fields = (
        CredentialField(
            "secret_api_key",
            "Secret API key (v2, sk_…)",
            True,
            "Project settings → API keys → + New secret API key → version V2, read-only for "
            "Charts & metrics and Project configuration. v1 keys and public keys (appl_, goog_) do not work.",
        ),
        CredentialField(
            "project_id",
            "Project ID",
            False,
            "Optional when the key can list projects. proj… or the dashboard address of the project.",
            optional=True,
        ),
    )

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        key = creds["secret_api_key"]
        if key.startswith(PUBLIC_KEY_PREFIXES):
            raise InvalidCredentials(
                "This is a public SDK key. Create a secret API key (V2) in "
                "RevenueCat → Project settings → API keys."
            )
        if creds.get("project_id"):
            creds["project_id"] = normalize_project_id(creds["project_id"])
        return creds

    def _headers(self, creds: dict[str, str]) -> dict[str, str]:
        return {"Authorization": f"Bearer {creds['secret_api_key']}", "Accept": "application/json"}

    def _check(self, resp: httpx.Response, what: str, permission: str) -> None:
        if resp.status_code == 401:
            raise InvalidCredentials(
                "RevenueCat rejected the key (401). Use a secret API key created as version V2; "
                "v1 keys do not work with the v2 API."
            )
        if resp.status_code == 403:
            raise InvalidCredentials(
                f"The API key may not read {what} (403). Edit the key in RevenueCat → Project settings → "
                f"API keys and give it read access to “{permission}”."
            )
        if resp.status_code == 404:
            raise InvalidCredentials(
                "RevenueCat did not find this project (404). Check the project ID, and that the key "
                "was created in the same project."
            )
        raise_for_provider(resp, "RevenueCat")

    def _projects(self, http: httpx.Client, creds: dict[str, str]) -> list[dict] | None:
        """Projects the key can see, or None when the key lacks that permission."""
        resp = http.get(f"{API}/projects", params={"limit": 100}, headers=self._headers(creds))
        if resp.status_code == 403:
            return None
        self._check(resp, "projects", "Project configuration → Projects")
        return resp.json().get("items", [])

    def _overview(self, http: httpx.Client, creds: dict[str, str]) -> dict:
        resp = http.get(
            f"{API}/projects/{creds['project_id']}/metrics/overview",
            params={"currency": "USD"},
            headers=self._headers(creds),
        )
        self._check(resp, "metrics", "Charts & metrics → Overview")
        return resp.json()

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        if not credentials.get("project_id"):
            projects = self._projects(http, credentials)
            if projects is None:
                raise InvalidCredentials(
                    "Enter the project ID, or give the key read access to “Project configuration → Projects”."
                )
            if not projects:
                raise InvalidCredentials("This key cannot see any RevenueCat project.")
            if len(projects) > 1:
                names = ", ".join(f"{p.get('name')} ({p.get('id')})" for p in projects[:10])
                raise InvalidCredentials(f"The key can see several projects; enter the project ID: {names}.")
            credentials["project_id"] = projects[0]["id"]  # stored with the other credentials
        self._overview(http, credentials)

    def _project_name(self, http: httpx.Client, creds: dict[str, str]) -> str:
        try:
            projects = self._projects(http, creds) or []
        except ProviderError:
            projects = []
        for p in projects:
            if p.get("id") == creds["project_id"]:
                return p.get("name") or creds["project_id"]
        return creds["project_id"]

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        data = self._overview(http, credentials)
        metrics = {m.get("id"): m for m in data.get("metrics", [])}
        actives = metrics.get("active_subscriptions") or metrics.get("actives")
        if actives is None and "mrr" not in metrics:
            raise ProviderError(
                "RevenueCat returned no subscription metrics for this project "
                f"(got: {', '.join(sorted(k for k in metrics if k)) or 'nothing'})."
            )
        currency = (data.get("currency") or "USD").upper()
        ref = f"revenuecat:{credentials['project_id']}"
        active = int((actives or {}).get("value") or 0)
        mrr = float((metrics.get("mrr") or {}).get("value") or 0)
        today = date.today()
        return FetchResult(
            apps={ref: AppInfo(self._project_name(http, credentials))},
            subscriptions=[
                NormalizedSubscriptionDay(
                    application_ref=ref,
                    day=min(today, end),
                    active=active,
                    new=0,
                    cancellations=0,
                    mrr_minor=round(mrr * 100),
                    currency=currency,
                )
            ],
            notes=["RevenueCat provides current values only; history accumulates with each daily sync."],
        )
