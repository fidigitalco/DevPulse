"""AdMob: daily impressions, clicks and estimated earnings per app (AdMob API v1).

AdMob reporting needs OAuth 2.0 user consent (service accounts are not supported). The AdMob
website itself has no "OAuth client" or API key: the client lives in Google Cloud Console.

* Easiest: the server operator sets GOOGLE_OAUTH_CLIENT_ID/SECRET once, and every user connects
  with "Sign in with Google" (``app.api.integrations`` handles the redirect).
* Otherwise: create an OAuth client in a Google Cloud project with the AdMob API enabled,
  authorise it once with the scope ``admob.readonly`` (for example in the OAuth 2.0 Playground),
  and paste the client ID, client secret and refresh token.

The publisher ID is optional: it is read from the account the token belongs to. DevPulse only
stores the credentials encrypted and exchanges the refresh token for short-lived access tokens.
"""

import logging
from datetime import date, datetime

import httpx

from app.currency import minor_unit
from app.integrations.base import (
    AppInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedAdDay,
    ProviderAdapter,
    ProviderError,
    raise_for_provider,
)
from app.integrations.google_auth import refresh_token_access

log = logging.getLogger(__name__)
API = "https://admob.googleapis.com/v1"
PLATFORMS = {"IOS": "ios", "ANDROID": "android"}
SCOPE = "https://www.googleapis.com/auth/admob.readonly"


def first_publisher_id(http: httpx.Client, access_token: str) -> str:
    """The publisher ID of the AdMob account the token can read."""
    resp = http.get(f"{API}/accounts", headers={"Authorization": f"Bearer {access_token}"})
    raise_for_provider(resp, "AdMob")
    accounts = resp.json().get("account") or []
    if not accounts:
        raise InvalidCredentials(
            "This Google account has no AdMob account. Sign in with the Google account you use for AdMob."
        )
    return accounts[0].get("publisherId") or accounts[0]["name"].removeprefix("accounts/")


def _d(d: date) -> dict:
    return {"year": d.year, "month": d.month, "day": d.day}


class AdMobAdapter(ProviderAdapter):
    provider_id = "admob"
    display_name = "AdMob"
    description = "Impressions, clicks, eCPM and estimated earnings from in-app advertising."
    capabilities = ("advertising",)
    reports_stores = ()
    docs_url = "https://developers.google.com/admob/api/v1/getting-started"
    credential_fields = (
        CredentialField(
            "client_id",
            "OAuth client ID",
            False,
            "Not in AdMob: console.cloud.google.com → APIs & Services → Credentials → "
            "Create credentials → OAuth client ID (…apps.googleusercontent.com).",
        ),
        CredentialField("client_secret", "OAuth client secret", True, "Of the same OAuth client (GOCSPX-…)."),
        CredentialField(
            "refresh_token",
            "Refresh token",
            True,
            "OAuth 2.0 Playground → use your own client → scope admob.readonly → exchange code (1//…).",
        ),
        CredentialField(
            "publisher_id",
            "Publisher ID",
            False,
            "Optional, found automatically. pub-XXXXXXXXXXXXXXXX (AdMob → Settings → Account information).",
            optional=True,
        ),
    )

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        if creds.get("publisher_id"):
            pub = creds["publisher_id"].removeprefix("accounts/")
            if not pub.startswith("pub-"):
                raise InvalidCredentials("The publisher ID looks like pub-1234567890123456.")
            creds["publisher_id"] = pub
        return creds

    def _headers(self, http, creds) -> dict[str, str]:
        token = refresh_token_access(
            http, creds["client_id"], creds["client_secret"], creds["refresh_token"], "AdMob"
        )
        return {"Authorization": f"Bearer {token}"}

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        if not credentials.get("publisher_id"):
            # Filled in here so it is stored with the other credentials.
            token = self._headers(http, credentials)["Authorization"].removeprefix("Bearer ")
            credentials["publisher_id"] = first_publisher_id(http, token)
            return
        resp = http.get(
            f"{API}/accounts/{credentials['publisher_id']}", headers=self._headers(http, credentials)
        )
        raise_for_provider(resp, "AdMob")

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        body = {
            "reportSpec": {
                "dateRange": {"startDate": _d(start), "endDate": _d(end)},
                "dimensions": ["DATE", "APP"],
                "metrics": ["IMPRESSIONS", "CLICKS", "ESTIMATED_EARNINGS"],
            }
        }
        resp = http.post(
            f"{API}/accounts/{credentials['publisher_id']}/networkReport:generate",
            json=body,
            headers=self._headers(http, credentials),
        )
        raise_for_provider(resp, "AdMob")
        result = parse_report(resp.json())
        try:
            apps = self._apps(http, credentials)
        except (ProviderError, httpx.HTTPError, ValueError) as e:  # names from the report still work
            log.info("AdMob app list unavailable: %s", e)
            apps = {}
        for ref in list(result.apps):
            known = apps.get(ref.removeprefix("admob:"))
            if known is not None:
                result.apps[ref] = known
        return result

    def _apps(self, http: httpx.Client, credentials: dict[str, str]) -> dict[str, AppInfo]:
        """AdMob app id -> name, platform and the store id it is linked to (package / Apple ID)."""
        out: dict[str, AppInfo] = {}
        headers = self._headers(http, credentials)
        page = None
        while True:
            params = {"pageSize": 1000, **({"pageToken": page} if page else {})}
            resp = http.get(
                f"{API}/accounts/{credentials['publisher_id']}/apps", params=params, headers=headers
            )
            raise_for_provider(resp, "AdMob")
            body = resp.json()
            for a in body.get("apps", []):
                linked = a.get("linkedAppInfo") or {}
                name = (
                    linked.get("displayName")
                    or (a.get("manualAppInfo") or {}).get("displayName")
                    or a["appId"]
                )
                platform = PLATFORMS.get(a.get("platform", ""))
                store_id = linked.get("appStoreId")
                out[a["appId"]] = AppInfo(
                    name,
                    (platform,) if platform else (),
                    store_id if platform == "android" else None,
                    (store_id,) if store_id else (),
                )
            page = body.get("nextPageToken")
            if not page:
                return out


def parse_report(items: list[dict]) -> FetchResult:
    result = FetchResult()
    currency = "USD"
    for item in items:
        if "header" in item:
            currency = (item["header"].get("localizationSettings") or {}).get("currencyCode", currency)
        row = item.get("row")
        if not row:
            continue
        dims, mets = row.get("dimensionValues", {}), row.get("metricValues", {})
        day = datetime.strptime(dims["DATE"]["value"], "%Y%m%d").date()
        app_id = dims.get("APP", {}).get("value", "unknown")
        ref = f"admob:{app_id}"
        result.apps.setdefault(ref, AppInfo(dims.get("APP", {}).get("displayLabel") or app_id))
        micros = int(mets.get("ESTIMATED_EARNINGS", {}).get("microsValue") or 0)
        result.ads.append(
            NormalizedAdDay(
                application_ref=ref,
                day=day,
                impressions=int(mets.get("IMPRESSIONS", {}).get("integerValue") or 0),
                clicks=int(mets.get("CLICKS", {}).get("integerValue") or 0),
                earnings_minor=round(micros / 10 ** (6 - minor_unit(currency))),
                currency=currency,
            )
        )
    return result
