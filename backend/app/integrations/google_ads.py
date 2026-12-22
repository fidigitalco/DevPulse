"""Google Ads: campaign cost per day, including app campaigns.

REST ``googleAds:searchStream`` with GAQL. Every request needs an OAuth access token of a Google
account that can see the ads *and* a developer token. The developer token belongs to a Google Ads
manager account; the server can provide one for everybody (GOOGLE_ADS_DEVELOPER_TOKEN) or the user
pastes their own.

Without a customer ID every account the Google user can open is read. Manager accounts hold no
campaigns themselves, so their client accounts are read instead.
"""

import re
from datetime import date

import httpx

from app.config import get_settings
from app.integrations.base import (
    CampaignInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedSpendDay,
    ProviderAdapter,
    ProviderError,
)
from app.integrations.google_auth import refresh_token_access

API = "https://googleads.googleapis.com/v26"
SCOPE = "https://www.googleapis.com/auth/adwords"
CLIENTS_QUERY = (
    "SELECT customer_client.id, customer_client.descriptive_name FROM customer_client "
    "WHERE customer_client.manager = FALSE AND customer_client.status = 'ENABLED'"
)
SPEND_QUERY = (
    "SELECT campaign.id, campaign.name, campaign.app_campaign_setting.app_id, customer.currency_code, "
    "segments.date, metrics.cost_micros, metrics.impressions, metrics.clicks, metrics.conversions "
    "FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}'"
)


def _error(resp: httpx.Response) -> str:
    """Google Ads hides the useful sentence inside the error details; streams wrap it in a list."""
    try:
        body = resp.json()
        err = (body[0] if isinstance(body, list) else body).get("error", {})
        for d in err.get("details") or []:
            for e in d.get("errors") or []:
                if e.get("message"):
                    return str(e["message"])[:300]
        return str(err.get("message") or "")[:300]
    except (ValueError, AttributeError, IndexError, KeyError):
        return ""


def _raise(resp: httpx.Response) -> None:
    if resp.status_code < 400:
        return
    detail = _error(resp)
    if resp.status_code in (401, 403):
        raise InvalidCredentials(f"Google Ads refused access ({resp.status_code}). {detail}".strip())
    raise ProviderError(f"Google Ads returned HTTP {resp.status_code}. {detail}".strip())


def _digits(v: str) -> str:
    return re.sub(r"\D", "", v or "")


class GoogleAdsAdapter(ProviderAdapter):
    provider_id = "google_ads"
    display_name = "Google Ads"
    description = "Cost, clicks and conversions of your Google campaigns, app campaigns included."
    capabilities = ("ad_spend",)
    docs_url = "https://developers.google.com/google-ads/api/docs/get-started/introduction"
    credential_fields = (
        CredentialField(
            "customer_id",
            "Customer ID",
            False,
            "123-456-7890, top right in Google Ads. Leave empty to read every account you can open.",
            optional=True,
        ),
        CredentialField(
            "developer_token",
            "Developer token",
            True,
            "Google Ads manager account → Admin → API Center. Not needed when this server has its own.",
            optional=True,
        ),
        CredentialField("client_id", "OAuth client ID", False, "Google Cloud Console → Credentials."),
        CredentialField("client_secret", "OAuth client secret", True, "From the same OAuth client."),
        CredentialField(
            "refresh_token",
            "Refresh token",
            True,
            "Created with the scope https://www.googleapis.com/auth/adwords.",
        ),
    )

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        if creds.get("customer_id"):
            creds["customer_id"] = _digits(creds["customer_id"])
            if len(creds["customer_id"]) != 10:
                raise InvalidCredentials("The customer ID has 10 digits, for example 123-456-7890.")
        if not self._developer_token(creds):
            raise InvalidCredentials("A Google Ads developer token is required.")
        return creds

    @staticmethod
    def _developer_token(creds: dict[str, str]) -> str:
        return creds.get("developer_token") or get_settings().google_ads_developer_token

    def _headers(self, http: httpx.Client, creds: dict[str, str]) -> dict[str, str]:
        token = refresh_token_access(
            http, creds["client_id"], creds["client_secret"], creds["refresh_token"], "Google Ads"
        )
        return {"Authorization": f"Bearer {token}", "developer-token": self._developer_token(creds)}

    def _search(self, http, headers, customer: str, query: str, login: str | None = None) -> list[dict]:
        h = {**headers, **({"login-customer-id": login} if login else {})}
        resp = http.post(
            f"{API}/customers/{customer}/googleAds:searchStream", json={"query": query}, headers=h
        )
        _raise(resp)
        return [row for batch in resp.json() or [] for row in batch.get("results") or []]

    def _accessible(self, http, headers) -> list[str]:
        resp = http.get(f"{API}/customers:listAccessibleCustomers", headers=headers)
        _raise(resp)
        return [_digits(n) for n in resp.json().get("resourceNames") or []]

    def _accounts(self, http, headers, creds) -> dict[str, str]:
        """Accounts with campaigns -> the account to sign in through (login-customer-id)."""
        wanted = creds.get("customer_id")
        out: dict[str, str] = {}
        problem: ProviderError | None = None
        for root in self._accessible(http, headers):
            try:
                clients = self._search(http, headers, root, CLIENTS_QUERY, root)
            except ProviderError as e:  # a closed or suspended account must not hide the others
                problem = e
                continue
            for row in clients:
                out.setdefault(str(row["customerClient"]["id"]), root)
        if wanted:
            # The ID may name a manager account: then its clients are meant.
            if wanted in out:
                return {wanted: out[wanted]}
            try:
                clients = self._search(http, headers, wanted, CLIENTS_QUERY, wanted)
            except ProviderError as e:
                raise InvalidCredentials(f"Account {wanted} cannot be opened by this Google user. {e}") from e
            return {str(r["customerClient"]["id"]): wanted for r in clients}
        if not out and problem:
            raise problem
        return out

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        if not self._accounts(http, self._headers(http, credentials), credentials):
            raise InvalidCredentials("This Google user has no Google Ads account with campaigns.")

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        from app.currency import minor_unit

        headers = self._headers(http, credentials)
        result = FetchResult()
        query = SPEND_QUERY.format(start=start.isoformat(), end=end.isoformat())
        for customer, login in self._accounts(http, headers, credentials).items():
            for row in self._search(http, headers, customer, query, login):
                campaign, metrics = row["campaign"], row.get("metrics") or {}
                ref = f"{customer}:{campaign['id']}"
                app_id = (campaign.get("appCampaignSetting") or {}).get("appId")
                result.campaigns[ref] = CampaignInfo(
                    campaign.get("name") or f"Campaign {campaign['id']}", app_id
                )
                currency = (row.get("customer") or {}).get("currencyCode") or "USD"
                micros = int(metrics.get("costMicros") or 0)
                result.spend.append(
                    NormalizedSpendDay(
                        campaign_ref=ref,
                        day=date.fromisoformat(row["segments"]["date"]),
                        spend_minor=round(micros / 10 ** (6 - minor_unit(currency))),
                        currency=currency,
                        impressions=int(metrics.get("impressions") or 0),
                        clicks=int(metrics.get("clicks") or 0),
                        # App campaigns optimise for installs; in others a conversion is something else.
                        installs=round(float(metrics.get("conversions") or 0)) if app_id else 0,
                    )
                )
        return result
