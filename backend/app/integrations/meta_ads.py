"""Meta Ads (Facebook and Instagram): campaign cost per day through the Marketing API.

A *system user* token from the user's own Business settings with ``ads_read`` never expires and needs
no app review, because it only reads the business's own ad account. Tokens made in the Graph API
Explorer work too, but expire after about 60 days.

The app a campaign promotes is read from its ad sets (``promoted_object.object_store_url``).
"""

import re
from datetime import date

import httpx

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

API = "https://graph.facebook.com/v27.0"
INSIGHT_FIELDS = "campaign_id,campaign_name,spend,impressions,clicks,actions,account_currency"
# One install is reported under several action types; the first one present is counted.
INSTALL_ACTIONS = ("mobile_app_install", "omni_app_install", "app_install")
MAX_PAGES = 500


def store_id(url: str) -> str | None:
    """The Apple ID or package name in a store link."""
    m = re.search(r"/id(\d+)", url or "") or re.search(r"[?&]id=([\w.]+)", url or "")
    return m.group(1) if m else None


def _installs(actions: list[dict] | None) -> int:
    by_type = {a.get("action_type"): a.get("value") for a in actions or []}
    for t in INSTALL_ACTIONS:
        if by_type.get(t):
            return round(float(by_type[t]))
    return 0


class MetaAdsAdapter(ProviderAdapter):
    provider_id = "meta_ads"
    display_name = "Meta Ads"
    description = "What your Facebook and Instagram campaigns cost, with clicks and app installs."
    capabilities = ("ad_spend",)
    docs_url = "https://developers.facebook.com/docs/marketing-api/system-users"
    credential_fields = (
        CredentialField(
            "ad_account_id", "Ad account ID", False, "The number after act= in the address of Ads Manager."
        ),
        CredentialField(
            "access_token",
            "Access token",
            True,
            "Business settings → System users → Generate token with the ads_read permission.",
        ),
    )

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        creds["ad_account_id"] = creds["ad_account_id"].removeprefix("act_").strip()
        if not creds["ad_account_id"].isdigit():
            raise InvalidCredentials("The ad account ID is a number, for example 1234567890.")
        return creds

    def _get(self, http, creds, path: str, params: dict) -> dict:
        resp = http.get(
            f"{API}/act_{creds['ad_account_id']}{path}",
            params=params,
            headers={"Authorization": f"Bearer {creds['access_token']}"},
        )
        if resp.status_code == 400:
            try:
                err = resp.json().get("error") or {}
            except ValueError:
                err = {}
            # 190: token expired or revoked; 10, 100/33 and 200-299: no permission for this account
            code = int(err.get("code") or 0)
            if code in (10, 190) or 200 <= code < 300 or err.get("error_subcode") == 33:
                raise InvalidCredentials(
                    f"Meta refused the token. {str(err.get('message') or '')[:300]}".strip()
                )
        raise_for_provider(resp, "Meta")
        return resp.json()

    def _pages(self, http, creds, path: str, params: dict):
        params = dict(params)
        for _ in range(MAX_PAGES):
            body = self._get(http, creds, path, params)
            yield from body.get("data") or []
            paging = body.get("paging") or {}
            after = (paging.get("cursors") or {}).get("after")
            if not paging.get("next") or not after:
                return
            params["after"] = after

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        self._get(http, credentials, "", {"fields": "account_id,currency"})
        self._get(http, credentials, "/insights", {"fields": "spend", "date_preset": "yesterday"})

    def _promoted(self, http, creds) -> dict[str, str]:
        """campaign id -> store id of the promoted app."""
        out: dict[str, str] = {}
        for a in self._pages(http, creds, "/adsets", {"fields": "campaign_id,promoted_object", "limit": 200}):
            sid = store_id((a.get("promoted_object") or {}).get("object_store_url") or "")
            if sid:
                out.setdefault(str(a.get("campaign_id")), sid)
        return out

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        result = FetchResult()
        try:
            promoted = self._promoted(http, credentials)
        except (ProviderError, httpx.HTTPError) as e:  # spend is still worth having without it
            promoted = {}
            result.notes.append(f"Meta did not say which app each campaign promotes: {e}")
        params = {
            "level": "campaign",
            "time_increment": 1,
            "time_range": f'{{"since":"{start.isoformat()}","until":"{end.isoformat()}"}}',
            "fields": INSIGHT_FIELDS,
            "limit": 200,
        }
        for row in self._pages(http, credentials, "/insights", params):
            ref = str(row["campaign_id"])
            result.campaigns[ref] = CampaignInfo(
                row.get("campaign_name") or f"Campaign {ref}", promoted.get(ref)
            )
            currency = str(row.get("account_currency") or "USD").upper()
            result.spend.append(
                NormalizedSpendDay(
                    campaign_ref=ref,
                    day=date.fromisoformat(row["date_start"]),
                    spend_minor=to_minor(row.get("spend"), currency),
                    currency=currency,
                    impressions=int(row.get("impressions") or 0),
                    clicks=int(row.get("clicks") or 0),
                    installs=_installs(row.get("actions")),
                )
            )
        return result
