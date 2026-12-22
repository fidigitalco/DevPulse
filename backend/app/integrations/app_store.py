"""App Store Connect: daily Sales and Subscription reports.

Authentication uses an App Store Connect API key (Users and Access → Integrations → Team keys)
with the *Sales* or *Finance* role: issuer ID, key ID and the .p8 private key. Requests are
signed with a short-lived ES256 JWT. The vendor number is shown in Payments and Financial Reports.

* ``SALES/SUMMARY`` (daily, version 1_1): one gzip TSV per day. In-app purchases and
  subscriptions are attributed to their parent app via *Parent Identifier*. Gross is
  ``units × customer price`` (customer currency), proceeds ``units × developer proceeds``
  (proceeds currency); the fee is their difference, converted to the proceeds currency when the
  two currencies differ. Negative units are refunds. First-time downloads come from the app
  product types (1, 1F, 1T, F1).
* ``SUBSCRIPTION/SUMMARY`` (daily, version 1_4): active paid subscriptions per app and MRR from
  developer proceeds (net of Apple's commission) and subscription duration.
* ``SUBSCRIPTION_EVENT/SUMMARY`` (daily, version 1_4): new paid subscriptions (Subscribe,
  Reactivate, a paid introductory offer, a free trial turning paid) and cancellations (Cancel).
  Renewals, plan changes and recovery from billing retry are neither. Without access to this
  report the sync still succeeds and counts none.

Apple publishes a day's report the following day; days without a report (404) are skipped.

* Analytics Reports (optional): impressions and product page views from *App Store Discovery and
  Engagement*, redownloads from *App Store Downloads*. They need an ONGOING report request per
  app, which only a key with the **Admin** role may create; Apple produces the first reports
  1-2 days later and keeps each daily instance for 35 days. Without access the sync still
  succeeds and only notes why these figures are missing.
"""

import csv
import gzip
import hashlib
import io
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta

import httpx
import jwt

from app.currency import minor_unit
from app.integrations.base import (
    AppInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedAnalyticsDay,
    NormalizedRevenue,
    NormalizedReview,
    NormalizedSubscriptionDay,
    ProviderAdapter,
    ProviderError,
    raise_for_provider,
)

API_ROOT = "https://api.appstoreconnect.apple.com"
API = f"{API_ROOT}/v1/salesReports"
DOWNLOAD_TYPES = {"1", "1F", "1T", "F1", "1E", "1EP", "1EU"}
MAX_REVIEW_PAGES = 25
IAP_TYPES = {"IA1", "IA9", "IAY", "IAC", "FI1", "IA1-M", "IA9-M", "IAY-M", "IAC-M"}
SUBSCRIPTION_TYPES = {"IAY", "IA9", "IAC", "IAY-M", "IA9-M", "IAC-M"}
PLATFORM_BY_TYPE = {"1": "ios", "1F": "ios", "1T": "ios", "F1": "macos"}
# Subscription events that start a paid subscription / end one (compared in lower case).
NEW_EVENTS = {"subscribe", "reactivate", "reactivate with upgrade", "reactivate with downgrade",
              "reactivate with crossgrade"}  # fmt: skip
CANCEL_EVENTS = {"cancel"}
DURATION_MONTHS = {
    "1 Week": 12 / 52,
    "1 Month": 1,
    "2 Months": 2,
    "3 Months": 3,
    "6 Months": 6,
    "1 Year": 12,
}


def _num(v: str | None) -> float:
    try:
        return float((v or "0").replace(",", ""))
    except ValueError:
        return 0.0


def _minor(amount: float, currency: str) -> int:
    return round(amount * 10 ** minor_unit(currency))


def parse_tsv(raw: bytes) -> list[dict[str, str]]:
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    text = data.decode("utf-8-sig")
    return [r for r in csv.DictReader(io.StringIO(text), delimiter="\t") if any(r.values())]


def parse_report_file(raw: bytes) -> list[dict[str, str]]:
    """An analytics report segment (gzip or plain; tab- or comma-separated). Keys are lower-cased:
    Apple says to rely on column names, which are not case sensitive."""
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    text = data.decode("utf-8-sig")
    header = text.split("\n", 1)[0]
    delimiter = "\t" if "\t" in header else ","
    rows = []
    for r in csv.DictReader(io.StringIO(text), delimiter=delimiter):
        if any(r.values()):
            rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in r.items()})
    return rows


def _parse_day(v: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(v[:10] if fmt == "%Y-%m-%d" else v, fmt).date()
        except ValueError:
            continue
    return None


def _local_time(v: str | None) -> datetime | None:
    """An ISO timestamp as the server's naive local time, like every stored timestamp."""
    if not v:
        return None
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return d.astimezone().replace(tzinfo=None) if d.tzinfo else d


# Analytics report metric extraction: (report kind, row) -> {metric: count}
def _discovery_metrics(row: dict[str, str]) -> dict[str, int]:
    event = row.get("event", "").lower()
    count = int(_num(row.get("counts")))
    if event == "impression":
        return {"impressions": count}
    if event == "page view" and row.get("page type", "").lower() == "product page":
        return {"page_views": count}
    return {}


def _download_metrics(row: dict[str, str]) -> dict[str, int]:
    if row.get("download type", "").lower() == "redownload":
        return {"redownloads": int(_num(row.get("counts")))}
    return {}


def _pick_report(reports: list[dict], *words: str) -> dict | None:
    named = [(r, (r.get("attributes") or {}).get("name", "").lower()) for r in reports]
    matches = [r for r, n in named if all(w in n for w in words)]
    return next((r for r in matches if "standard" in _name(r)), matches[0] if matches else None)


def _name(r: dict) -> str:
    return (r.get("attributes") or {}).get("name", "").lower()


class StoreAnalytics:
    def __init__(self) -> None:
        self.days: dict[tuple[str, date], dict[str, int]] = {}
        self.names: dict[str, str] = {}
        self.ids: dict[str, tuple[str | None, str]] = {}  # ref -> (bundle id, Apple ID)


class AppStoreConnectAdapter(ProviderAdapter):
    provider_id = "app_store_connect"
    display_name = "App Store Connect"
    description = "Sales, proceeds, subscriptions and downloads for your iOS and macOS apps."
    capabilities = ("revenue", "subscriptions", "app_analytics", "reviews")
    reports_stores = ("app_store",)
    docs_url = "https://developer.apple.com/documentation/appstoreconnectapi/creating-api-keys-for-app-store-connect-api"
    credential_fields = (
        CredentialField(
            "issuer_id", "Issuer ID", False, "Users and Access → Integrations → App Store Connect API."
        ),
        CredentialField("key_id", "Key ID", False, "ID of a team API key with the Sales or Finance role."),
        CredentialField(
            "private_key",
            "Private key (.p8 contents)",
            True,
            "Paste the whole .p8 file, including the BEGIN/END lines.",
            True,
        ),
        CredentialField(
            "vendor_number", "Vendor number", False, "Payments and Financial Reports, top left (8 digits)."
        ),
    )

    # ------------------------------------------------------------------- auth
    def _token(self, creds: dict[str, str]) -> str:
        now = int(time.time())
        try:
            return jwt.encode(
                {"iss": creds["issuer_id"], "iat": now, "exp": now + 1200, "aud": "appstoreconnect-v1"},
                creds["private_key"],
                algorithm="ES256",
                headers={"kid": creds["key_id"], "typ": "JWT"},
            )
        except (ValueError, TypeError) as e:
            raise InvalidCredentials(
                "The .p8 private key could not be read. Paste the whole file contents."
            ) from e

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        # The page shows "Vendor # 85123456"; people copy the label along with the number.
        digits = "".join(ch for ch in creds["vendor_number"] if ch.isdigit())
        if digits:
            creds["vendor_number"] = digits
        if "@" in creds["issuer_id"]:
            raise InvalidCredentials(
                "The Issuer ID is a code like 57246542-96fe-1a63-e053-0824d011072a shown above the "
                "API keys list, not an e-mail address."
            )
        if "BEGIN PRIVATE KEY" not in creds["private_key"]:
            raise InvalidCredentials(
                "The private key must be the contents of the .p8 file (-----BEGIN PRIVATE KEY-----)."
            )
        self._token(creds)  # fail early on malformed keys
        return creds

    def _report(
        self, http, token: str, creds, report_type: str, sub: str, version: str, day: date
    ) -> list[dict]:
        resp = http.get(
            API,
            params={
                "filter[frequency]": "DAILY",
                "filter[reportType]": report_type,
                "filter[reportSubType]": sub,
                "filter[vendorNumber]": creds["vendor_number"],
                "filter[reportDate]": day.isoformat(),
                "filter[version]": version,
            },
            headers={"Authorization": f"Bearer {token}", "Accept": "application/a-gzip"},
        )
        if resp.status_code == 404:
            return []  # no sales that day, or the report is not published yet
        raise_for_provider(resp, "App Store Connect")
        return parse_tsv(resp.content)

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        token = self._token(credentials)
        # A 404 for yesterday still proves the key and vendor number are accepted.
        self._report(http, token, credentials, "SALES", "SUMMARY", "1_1", date.today() - timedelta(days=2))

    # ------------------------------------------------------------------ fetch
    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        token, issued = self._token(credentials), time.monotonic()
        result = FetchResult()
        downloads: dict[tuple[str, date], int] = defaultdict(int)
        sku_names: dict[str, str] = {}
        sku_platforms: dict[str, set[str]] = defaultdict(set)
        sku_apple: dict[str, str] = {}  # app SKU -> Apple ID, from the sales report
        events: dict[tuple[str, date], list[int]] = defaultdict(
            lambda: [0, 0]
        )  # (ref, day) -> [new, cancels]
        events_ok = True
        d = start
        while d <= min(end, date.today() - timedelta(days=1)):
            if time.monotonic() - issued > 900:  # tokens live 20 minutes
                token, issued = self._token(credentials), time.monotonic()
            for i, row in enumerate(self._report(http, token, credentials, "SALES", "SUMMARY", "1_1", d)):
                self._sales_row(row, i, d, result, downloads, sku_names, sku_platforms, fx, sku_apple)
            for row in self._report(http, token, credentials, "SUBSCRIPTION", "SUMMARY", "1_4", d):
                self._subscription_row(row, d, result, sku_names, sku_apple)
            if events_ok:
                try:
                    rows = self._report(http, token, credentials, "SUBSCRIPTION_EVENT", "SUMMARY", "1_4", d)
                except (ProviderError, InvalidCredentials) as e:
                    events_ok = False
                    result.notes.append(f"New subscriptions and cancellations are unavailable: {e}")
                    rows = []
                for row in rows:
                    self._event_row(row, d, events, sku_names, sku_apple)
            d += timedelta(days=1)
        self._apply_events(result, events)
        for (ref, day), n in downloads.items():
            result.analytics.append(NormalizedAnalyticsDay(ref, day, downloads=n))
        refs = {r.application_ref for r in result.revenue} | set(
            downloads_ref for downloads_ref, _ in downloads
        )
        refs |= {s.application_ref for s in result.subscriptions}
        state = {"token": token, "issued": issued}

        def fresh_token() -> str:
            if time.monotonic() - state["issued"] > 900:
                state["token"], state["issued"] = self._token(credentials), time.monotonic()
            return state["token"]

        store = self._store_analytics(http, fresh_token, start, min(end, date.today()), result.notes)
        self._reviews(http, fresh_token, store.ids, start, result)
        for (ref, day), metrics in store.days.items():
            result.analytics.append(NormalizedAnalyticsDay(ref, day, **metrics))
            refs.add(ref)
        for ref, name in store.names.items():
            sku_names.setdefault(ref.split(":", 1)[1], name)
        for ref in refs | set(store.ids):
            sku = ref.split(":", 1)[1]
            bundle_id, apple_id = store.ids.get(ref, (None, None))
            # Without the apps API (key role too narrow) the sales report still gives the Apple ID,
            # which AdMob reports as the iOS app's store id: enough to match the two.
            apple_id = apple_id or sku_apple.get(sku)
            result.apps[ref] = AppInfo(
                sku_names.get(sku, sku),
                tuple(sorted(sku_platforms.get(sku, {"ios"}))),
                bundle_id,
                (apple_id,) if apple_id else (),
            )
        return result

    # ---------------------------------------------------------------- reviews
    def _reviews(self, http, token_fn, ids: dict, start: date, result: FetchResult) -> None:
        """Written reviews since ``start``, newest first. Needs a key that may read the apps (App
        Manager, Admin, Customer Support…); a sales-only key simply gets none."""
        for ref, (_bundle, apple_id) in ids.items():
            url: str | None = f"/v1/apps/{apple_id}/customerReviews"
            params = {"sort": "-createdDate", "limit": 200, "include": "response"}
            for _ in range(MAX_REVIEW_PAGES):
                try:
                    resp = self._api(http, token_fn(), url, params)
                    raise_for_provider(resp, "App Store Connect")
                except (ProviderError, httpx.HTTPError) as e:
                    result.notes.append(f"App Store reviews are unavailable: {e}")
                    return
                body = resp.json()
                replies = {
                    i["id"]: i.get("attributes") or {}
                    for i in body.get("included") or []
                    if i.get("type") == "customerReviewResponses"
                }
                oldest = None
                for r in body.get("data") or []:
                    a = r.get("attributes") or {}
                    oldest = _local_time(a.get("createdDate"))
                    if oldest is None or oldest.date() < start:
                        continue
                    link = ((r.get("relationships") or {}).get("response") or {}).get("data") or {}
                    reply = replies.get(link.get("id")) or {}
                    result.reviews.append(
                        NormalizedReview(
                            application_ref=ref,
                            external_id=str(r["id"]),
                            rating=int(a.get("rating") or 0),
                            reviewed_at=oldest,
                            title=a.get("title") or "",
                            body=a.get("body") or "",
                            author=a.get("reviewerNickname") or "",
                            territory=a.get("territory") or "",
                            reply=reply.get("responseBody"),
                            replied_at=_local_time(reply.get("lastModifiedDate")),
                        )
                    )
                url, params = (body.get("links") or {}).get("next"), None
                if not url or oldest is None or oldest.date() < start:
                    break

    def reply_to_review(self, credentials, http, store_ref: str, review_id: str, text: str) -> None:
        body = {
            "data": {
                "type": "customerReviewResponses",
                "attributes": {"responseBody": text},
                "relationships": {"review": {"data": {"type": "customerReviews", "id": review_id}}},
            }
        }
        resp = self._api(http, self._token(credentials), "/v1/customerReviewResponses", None, "POST", body)
        raise_for_provider(resp, "App Store Connect")

    # ------------------------------------------------------- analytics reports
    def _api(
        self, http, token: str, path: str, params=None, method: str = "GET", body=None
    ) -> httpx.Response:
        url = path if path.startswith("http") else f"{API_ROOT}{path}"
        return http.request(
            method, url, params=params, json=body, headers={"Authorization": f"Bearer {token}"}
        )

    def _paged(self, http, token_fn: Callable[[], str], path: str, params=None) -> list[dict]:
        out: list[dict] = []
        url: str | None = path
        while url:
            resp = self._api(http, token_fn(), url, params if url == path else None)
            raise_for_provider(resp, "App Store Connect")
            body = resp.json()
            out += body.get("data") or []
            url = (body.get("links") or {}).get("next")
        return out

    def _ongoing_request(self, http, token_fn, app_id: str, notes: list[str], app_name: str) -> str | None:
        existing = self._paged(
            http, token_fn, f"/v1/apps/{app_id}/analyticsReportRequests", {"filter[accessType]": "ONGOING"}
        )
        live = [r for r in existing if not (r.get("attributes") or {}).get("stoppedDueToInactivity")]
        if live:
            return live[0]["id"]
        body = {
            "data": {
                "type": "analyticsReportRequests",
                "attributes": {"accessType": "ONGOING"},
                "relationships": {"app": {"data": {"type": "apps", "id": app_id}}},
            }
        }
        resp = self._api(http, token_fn(), "/v1/analyticsReportRequests", method="POST", body=body)
        raise_for_provider(resp, "App Store Connect")
        notes.append(
            f"Requested App Store analytics reports for {app_name}; Apple delivers the first ones "
            "in 1-2 days."
        )
        return resp.json()["data"]["id"]

    def _store_analytics(self, http, token_fn, start: date, end: date, notes: list[str]) -> "StoreAnalytics":
        out = StoreAnalytics()
        try:
            apps = self._paged(
                http, token_fn, "/v1/apps", {"limit": 200, "fields[apps]": "name,sku,bundleId"}
            )
        except ProviderError as e:
            notes.append(f"App Store analytics (impressions, page views) skipped: {e}")
            return out
        listed = []
        # Every app in the account becomes an application, also a new one without sales yet.
        for app in apps:
            attrs = app.get("attributes") or {}
            ref = f"asc:{attrs.get('sku') or app['id']}"
            out.ids[ref] = (attrs.get("bundleId"), str(app["id"]))
            if attrs.get("name"):
                out.names[ref] = attrs["name"]
            listed.append((app, ref, attrs.get("name") or ref))
        for app, ref, name in listed:
            try:
                request_id = self._ongoing_request(http, token_fn, app["id"], notes, name)
                if request_id is None:
                    continue
                reports = self._paged(http, token_fn, f"/v1/analyticsReportRequests/{request_id}/reports")
                for report, extract in (
                    (_pick_report(reports, "discovery and engagement"), _discovery_metrics),
                    (_pick_report(reports, "download"), _download_metrics),
                ):
                    if report is not None:
                        self._read_report(http, token_fn, report["id"], ref, start, end, extract, out)
            except InvalidCredentials as e:
                notes.append(
                    f"App Store analytics (impressions, page views) need an API key with the Admin role: {e}"
                )
                return out
            except ProviderError as e:
                notes.append(f"App Store analytics for {name} skipped: {e}")
                continue
        return out

    def _read_report(self, http, token_fn, report_id: str, ref: str, start, end, extract, out) -> None:
        instances = self._paged(
            http,
            token_fn,
            f"/v1/analyticsReports/{report_id}/instances",
            {"filter[granularity]": "DAILY", "limit": 200},
        )
        dated = []
        for inst in instances:
            processed = _parse_day((inst.get("attributes") or {}).get("processingDate") or "")
            # An instance for day X is processed on or after X, so this covers every day >= start.
            if processed and processed >= start:
                dated.append((processed, inst["id"]))
        for _, instance_id in sorted(dated):
            totals: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))
            for seg in self._paged(http, token_fn, f"/v1/analyticsReportInstances/{instance_id}/segments"):
                url = (seg.get("attributes") or {}).get("url")
                if not url:
                    continue
                resp = http.get(url)  # pre-signed, valid for 5 minutes; no Authorization header
                raise_for_provider(resp, "App Store Connect")
                for row in parse_report_file(resp.content):
                    day = _parse_day(row.get("date", ""))
                    if day is None or not start <= day <= end:
                        continue
                    for metric, n in extract(row).items():
                        totals[day][metric] += n
            # A later instance restating a day replaces the earlier figures for that day.
            for day, metrics in totals.items():
                out.days.setdefault((ref, day), {}).update(metrics)

    def _sales_row(
        self, row, index, day, result, downloads, sku_names, sku_platforms, fx, sku_apple=None
    ) -> None:
        ptype = (row.get("Product Type Identifier") or "").strip()
        sku = (row.get("SKU") or "").strip()
        parent = (row.get("Parent Identifier") or "").strip()
        units = int(_num(row.get("Units")))
        if ptype in DOWNLOAD_TYPES:
            sku_names[sku] = row.get("Title") or sku
            sku_platforms[sku].add(PLATFORM_BY_TYPE.get(ptype, "ios"))
            apple_id = (row.get("Apple Identifier") or "").strip()
            if sku_apple is not None and apple_id and not parent:
                sku_apple.setdefault(sku, apple_id)
            if units > 0:
                downloads[(f"asc:{sku}", day)] += units
        app_sku = parent if ptype in IAP_TYPES and parent else sku
        price = _num(row.get("Customer Price"))
        proceeds = _num(row.get("Developer Proceeds"))
        if not units or (price == 0 and proceeds == 0):
            return  # free downloads, updates, re-downloads
        cust_cur = (row.get("Customer Currency") or "USD").strip().upper()
        proc_cur = (row.get("Currency of Proceeds") or cust_cur).strip().upper()
        gross, net = abs(units) * price, abs(units) * proceeds
        if cust_cur != proc_cur:
            converted = fx.between(gross, cust_cur, proc_cur, day) if fx else None
            if converted is None:
                result.notes.append(
                    f"No {cust_cur}->{proc_cur} rate for {day}; gross shown equal to proceeds."
                )
            gross = net if converted is None else converted
        fee = max(gross - net, 0.0)
        kind = "refund" if units < 0 else ("subscription" if ptype in SUBSCRIPTION_TYPES else "purchase")
        line = "\t".join(f"{k}={v}" for k, v in sorted(row.items()))
        digest = hashlib.sha1(f"{day}|{index}|{line}".encode()).hexdigest()[:20]
        result.revenue.append(
            NormalizedRevenue(
                application_ref=f"asc:{app_sku}",
                store="app_store",
                kind=kind,
                transaction_ref=f"asc:{day.isoformat()}:{digest}",
                occurred_on=day,
                amount_minor=_minor(gross, proc_cur),
                fee_minor=-_minor(fee, proc_cur) if kind == "refund" else _minor(fee, proc_cur),
                currency=proc_cur,
            )
        )

    @staticmethod
    def _sub_ref(row, sku_names, sku_apple) -> str:
        name = (row.get("App Name") or "").strip()
        apple_id = (row.get("App Apple ID") or "").strip()
        # Match the app to its SKU (from the sales report) by Apple ID, then by name; fall back to the
        # Apple ID itself (which would otherwise give the same app a second link).
        sku = next((s for s, a in (sku_apple or {}).items() if apple_id and a == apple_id), None)
        sku = sku or next((s for s, n in sku_names.items() if n == name), None)
        ref = f"asc:{sku}" if sku else f"asc:{apple_id or name}"
        if not sku:
            sku_names.setdefault(ref.split(":", 1)[1], name or apple_id)
        return ref

    def _event_row(self, row, day, events, sku_names, sku_apple=None) -> None:
        event = (row.get("Event") or "").strip().lower()
        if not event:
            return
        intro = (row.get("Introductory Price Type") or "").strip().lower()
        free_trial = "free" in intro
        if event in NEW_EVENTS:
            idx = 0
        elif event == "start introductory price" and intro and not free_trial:
            idx = 0  # a paid introductory offer counts as active from the start
        elif event == "paid subscription from introductory price" and (free_trial or not intro):
            idx = 0  # a free trial turned paid
        elif event in CANCEL_EVENTS:
            idx = 1
        else:
            return
        qty = int(_num(row.get("Quantity")) or 1)
        events[(self._sub_ref(row, sku_names, sku_apple), day)][idx] += qty

    @staticmethod
    def _apply_events(result: FetchResult, events) -> None:
        """Put event counts on the day's subscription row of the app (or a row of their own)."""
        if not events:
            return
        rows = {(s.application_ref, s.day): i for i, s in enumerate(result.subscriptions)}
        for (ref, day), (new, cancels) in events.items():
            i = rows.get((ref, day))
            if i is None:
                result.subscriptions.append(NormalizedSubscriptionDay(ref, day, 0, new, cancels, 0, "USD"))
                rows[(ref, day)] = len(result.subscriptions) - 1
            else:
                s = result.subscriptions[i]
                result.subscriptions[i] = replace(s, new=s.new + new, cancellations=s.cancellations + cancels)

    def _subscription_row(self, row, day, result, sku_names, sku_apple=None) -> None:
        ref = self._sub_ref(row, sku_names, sku_apple)
        active = int(
            _num(row.get("Active Standard Price Subscriptions"))
            + _num(row.get("Active Pay Up Front Introductory Offer Subscriptions"))
            + _num(row.get("Active Pay As You Go Introductory Offer Subscriptions"))
            + _num(row.get("Active Pay Up Front Promotional Offer Subscriptions"))
            + _num(row.get("Active Pay As You Go Promotional Offer Subscriptions"))
        )
        if not active:
            return
        months = DURATION_MONTHS.get((row.get("Standard Subscription Duration") or "").strip(), 1)
        cur = (row.get("Proceeds Currency") or row.get("Customer Currency") or "USD").strip().upper()
        price = _num(row.get("Developer Proceeds")) or _num(row.get("Customer Price"))
        result.subscriptions.append(
            NormalizedSubscriptionDay(ref, day, active, 0, 0, _minor(active * price / months, cur), cur)
        )
