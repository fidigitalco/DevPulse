"""Ad revenue from mediation platforms: AppLovin MAX and Unity LevelPlay (ironSource).

Both report what every mediated network paid, per app and day. AdMob is often one of those networks
and also has its own integration, so rows keep the network's name and the sync leaves AdMob's part
out while AdMob is connected (``services.sync``): the same money is never counted twice.
"""

from collections import defaultdict
from datetime import date, timedelta

import httpx

from app.integrations.base import (
    AppInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedAdDay,
    ProviderAdapter,
    ProviderError,
    raise_for_provider,
    to_minor,
)

PLATFORMS = {"ios": "ios", "android": "android", "fireos": "android", "amazon": "android"}


def is_admob(network: str) -> bool:
    return "admob" in network.lower().replace(" ", "").replace("_", "")


class _Totals:
    """Sums decimal revenue per app, day and (AdMob / other) before rounding to cents: a network can
    earn a fraction of a cent a day, and rounding each row would lose it."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, date, bool], list[float]] = defaultdict(lambda: [0, 0, 0.0])

    def add(self, ref: str, day: str, network: str, impressions, clicks, revenue) -> None:
        r = self.rows[(ref, date.fromisoformat(str(day)[:10]), is_admob(network))]
        r[0] += int(float(impressions or 0))
        r[1] += int(float(clicks or 0))
        r[2] += float(revenue or 0)

    def days(self) -> list[NormalizedAdDay]:
        return [
            NormalizedAdDay(
                ref, day, int(imp), int(clk), to_minor(rev, "USD"), "USD", network="admob" if admob else ""
            )
            for (ref, day, admob), (imp, clk, rev) in self.rows.items()
        ]


class AppLovinMaxAdapter(ProviderAdapter):
    provider_id = "applovin_max"
    display_name = "AppLovin MAX"
    description = "Ad earnings and impressions from every network MAX mediates."
    capabilities = ("advertising",)
    docs_url = "https://support.axon.ai/en/max/reporting-apis/revenue-reporting-api"
    demo_supported = False
    MAX_HISTORY_DAYS = 45
    URL = "https://r.applovin.com/maxReport"
    PAGE = 10000
    credential_fields = (
        CredentialField(
            "report_key", "Report key", True, "AppLovin dashboard → Account → General → Keys → Report Key."
        ),
    )

    def _report(self, http, creds, start: date, end: date, limit: int, offset: int = 0) -> list[dict]:
        resp = http.get(
            self.URL,
            params={
                "api_key": creds["report_key"],
                "start": start.isoformat(),
                "end": end.isoformat(),
                "columns": "day,application,package_name,platform,network,impressions,estimated_revenue",
                "format": "json",
                "limit": limit,
                "offset": offset,
            },
        )
        raise_for_provider(resp, "AppLovin")
        try:
            body = resp.json()
        except ValueError as e:
            raise ProviderError("AppLovin returned something that is not a report.") from e
        if body.get("code", 200) in (401, 403):
            raise InvalidCredentials("AppLovin rejected the report key.")
        return body.get("results") or []

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        day = date.today() - timedelta(days=1)
        self._report(http, credentials, day, day, 1)

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        result, totals = FetchResult(), _Totals()
        start = max(start, date.today() - timedelta(days=self.MAX_HISTORY_DAYS - 1))
        offset = 0
        while start <= end:
            rows = self._report(http, credentials, start, end, self.PAGE, offset)
            for r in rows:
                package = r.get("package_name") or r.get("application") or "unknown"
                platform = PLATFORMS.get(str(r.get("platform") or "").lower())
                ref = f"max:{platform or 'app'}:{package}"
                result.apps.setdefault(
                    ref, AppInfo(r.get("application") or package, (platform,) if platform else (), package)
                )
                totals.add(
                    ref, r["day"], r.get("network") or "", r.get("impressions"), 0, r.get("estimated_revenue")
                )
            offset += len(rows)
            if len(rows) < self.PAGE:
                break
        result.ads = totals.days()
        return result


class LevelPlayAdapter(ProviderAdapter):
    provider_id = "levelplay"
    display_name = "Unity LevelPlay"
    description = "Ad earnings and impressions from ironSource and the networks LevelPlay mediates."
    capabilities = ("advertising",)
    docs_url = "https://developers.is.com/ironsource-mobile/air/reporting/"
    demo_supported = False
    BASE = "https://platform.ironsrc.com"
    PAGE = 5000
    CHUNK_DAYS = 30
    credential_fields = (
        CredentialField("secret_key", "Secret key", True, "LevelPlay → My account → API credentials."),
        CredentialField("refresh_token", "Refresh token", True, "On the same page, next to the secret key."),
    )

    def _headers(self, http: httpx.Client, creds: dict[str, str]) -> dict[str, str]:
        resp = http.get(
            f"{self.BASE}/partners/publisher/auth",
            headers={"secretkey": creds["secret_key"], "refreshToken": creds["refresh_token"]},
        )
        if resp.status_code in (400, 401, 403):
            raise InvalidCredentials("LevelPlay rejected the secret key or the refresh token.")
        raise_for_provider(resp, "LevelPlay")
        token = resp.text.strip().strip('"')
        if token.count(".") != 2:
            raise ProviderError("LevelPlay returned no access token.")
        return {"Authorization": f"Bearer {token}"}

    def _apps(self, http, headers) -> dict[str, dict]:
        resp = http.get(f"{self.BASE}/partners/publisher/applications/v6", headers=headers)
        raise_for_provider(resp, "LevelPlay")
        return {str(a.get("appKey")): a for a in resp.json() or [] if isinstance(a, dict)}

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        self._apps(http, self._headers(http, credentials))

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        headers = self._headers(http, credentials)
        apps = self._apps(http, headers)
        result, totals = FetchResult(), _Totals()
        while start <= end:
            last = min(end, start + timedelta(days=self.CHUNK_DAYS - 1))
            page = 1
            while True:
                resp = http.get(
                    f"{self.BASE}/levelPlay/reporting/v1",
                    params={
                        "startDate": start.isoformat(),
                        "endDate": last.isoformat(),
                        "metrics": "revenue,impressions,clicks",
                        "breakdowns": "date,app,platform,adNetwork",
                        "page": page,
                        "resultsPerPage": self.PAGE,
                    },
                    headers=headers,
                )
                raise_for_provider(resp, "LevelPlay")
                body = resp.json()
                rows = body.get("data") or []
                for r in rows:
                    key = str(r.get("appKey") or r.get("appName") or "unknown")
                    info = apps.get(key) or {}
                    platform = PLATFORMS.get(str(r.get("platform") or info.get("platform") or "").lower())
                    ref = f"levelplay:{key}"
                    result.apps.setdefault(
                        ref,
                        AppInfo(
                            r.get("appName") or info.get("appName") or key,
                            (platform,) if platform else (),
                            info.get("bundleId"),
                        ),
                    )
                    network = str(r.get("adNetwork") or r.get("providerName") or "")
                    totals.add(
                        ref, r["date"], network, r.get("impressions"), r.get("clicks"), r.get("revenue")
                    )
                size = int(body.get("pageSize") or self.PAGE)
                if not rows or page * size >= int(body.get("totalResults") or 0):
                    break
                page += 1
            start = last + timedelta(days=1)
        result.ads = totals.days()
        return result
