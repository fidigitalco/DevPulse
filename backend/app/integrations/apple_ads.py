"""Apple Ads (formerly Apple Search Ads): what App Store campaigns cost, per day.

Uses the Apple Ads Platform API (v1); the older Campaign Management API v5 is switched off in
January 2027. Sign-in is OAuth client credentials: DevPulse signs a short-lived ES256 client secret
with the user's own private key (an API user with the *API Account Read Only* role is enough) and
exchanges it for a one-hour access token.

Reports are asked for in UTC days, 90 days back at most (Apple's limit for daily rows).
"""

import time
from datetime import date, timedelta

import httpx
import jwt

from app.integrations.base import (
    CampaignInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedSpendDay,
    ProviderAdapter,
    ProviderError,
    raise_for_provider,
    to_minor,
)

API = "https://api.ads.apple.com/v1"
TOKEN_URL = "https://appleid.apple.com/auth/oauth2/token"
MAX_HISTORY_DAYS = 90
PAGE = 1000
MAX_PAGES = 200


def _count(metrics: dict, *names: str) -> int:
    for n in names:
        if metrics.get(n) not in (None, ""):
            return int(float(metrics[n]))
    return 0


class AppleAdsAdapter(ProviderAdapter):
    provider_id = "apple_ads"
    display_name = "Apple Ads"
    description = "What your App Store search and browse campaigns cost, with taps and installs."
    capabilities = ("ad_spend",)
    docs_url = "https://ads.apple.com/help/campaigns/0022-use-the-campaign-management-api"
    credential_fields = (
        CredentialField("client_id", "Client ID", False, "Shown after you save the public key."),
        CredentialField("team_id", "Team ID", False, "On the same page; often equal to the client ID."),
        CredentialField("key_id", "Key ID", False, "Shown next to the client ID."),
        CredentialField("ad_account_id", "Ad account (org) ID", False, "The number of your campaign group."),
        CredentialField(
            "private_key",
            "Private key (PEM)",
            True,
            "The EC private key whose public half you uploaded, including the BEGIN/END lines.",
            True,
        ),
    )

    def _client_secret(self, creds: dict[str, str]) -> str:
        now = int(time.time())
        try:
            return jwt.encode(
                {
                    "sub": creds["client_id"],
                    "iss": creds["team_id"],
                    "aud": "https://appleid.apple.com",
                    "iat": now,
                    "exp": now + 3600,
                },
                creds["private_key"],
                algorithm="ES256",
                headers={"kid": creds["key_id"]},
            )
        except (ValueError, TypeError, jwt.PyJWTError) as e:
            raise InvalidCredentials(
                "The private key could not be read. Paste the whole EC (prime256v1) key file."
            ) from e

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        if not creds["ad_account_id"].isdigit():
            raise InvalidCredentials("The ad account (org) ID is a number.")
        if "PUBLIC KEY" in creds["private_key"]:
            raise InvalidCredentials("This is the public key. Paste the private key instead.")
        self._client_secret(creds)  # fail early on malformed keys
        return creds

    def _headers(self, http: httpx.Client, creds: dict[str, str]) -> dict[str, str]:
        resp = http.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": creds["client_id"],
                "client_secret": self._client_secret(creds),
                "scope": "searchadsorg",
            },
        )
        if resp.status_code in (400, 401):
            raise InvalidCredentials("Apple rejected the client ID, team ID, key ID or private key.")
        raise_for_provider(resp, "Apple Ads")
        token = resp.json().get("access_token")
        if not token:
            raise ProviderError("Apple Ads returned no access token.")
        return {"Authorization": f"Bearer {token}", "X-AP-Context": f"adAccountId={creds['ad_account_id']}"}

    def _query(self, http, headers, path: str, body: dict):
        """Every item of a paged query. Apple sends no total: the end is an empty page."""
        offset = 0
        for _ in range(MAX_PAGES):
            page = {**body, "pagination": {"offset": offset, "pageSize": PAGE}}
            resp = http.post(f"{API}{path}", json=page, headers=headers)
            raise_for_provider(resp, "Apple Ads")
            result = resp.json().get("result") or []
            items = (result.get("rows") or []) if isinstance(result, dict) else result
            if not items:
                return
            yield from items
            offset += len(items)

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        headers = self._headers(http, credentials)
        resp = http.post(
            f"{API}/campaigns/query", json={"pagination": {"offset": 0, "pageSize": 1}}, headers=headers
        )
        raise_for_provider(resp, "Apple Ads")

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        headers = self._headers(http, credentials)
        result = FetchResult()
        deleted = [{"field": "deleted", "operator": "EQUALS", "value": True}]
        for filters in ({}, {"filters": deleted}):  # deleted campaigns are only listed when asked for
            for c in self._query(http, headers, "/campaigns/query", filters):
                store = c.get("promotedObjectId") or c.get("adamId")
                result.campaigns[str(c["id"])] = CampaignInfo(
                    c.get("name") or f"Campaign {c['id']}", str(store) if store else None
                )
        start = max(start, date.today() - timedelta(days=MAX_HISTORY_DAYS - 1))
        if start > end:
            return result
        window = {"start": start.isoformat(), "end": end.isoformat(), "timeZone": "UTC"}
        single = start == end
        if not single:  # a one-day report has no daily rows, only its total
            window["granularity"] = "DAILY"
        body = {"timeRange": window}
        for row in self._query(http, headers, "/reports/apps/campaigns/query", body):
            meta = row.get("metadata") or {}
            ref = str(meta.get("id") or meta.get("campaignId") or "")
            if not ref:
                continue
            if ref not in result.campaigns:
                result.campaigns[ref] = CampaignInfo(meta.get("name") or f"Campaign {ref}")
            days = (
                [{**(row.get("totalMetrics") or {}), "date": start.isoformat()}]
                if single
                else row.get("granularMetrics") or []
            )
            for m in days:
                money = m.get("localSpend") or {}
                currency = str(money.get("currency") or "USD").upper()
                item = NormalizedSpendDay(
                    campaign_ref=ref,
                    day=date.fromisoformat(str(m["date"])[:10]),
                    spend_minor=to_minor(money.get("amount"), currency),
                    currency=currency,
                    impressions=_count(m, "impressions"),
                    clicks=_count(m, "taps", "clicks"),
                    installs=_count(m, "totalInstalls", "installs", "tapInstalls"),
                )
                if item.spend_minor or item.impressions or item.clicks:
                    result.spend.append(item)
        return result
