"""Google Play Console: monthly earnings, sales and install reports from Cloud Storage.

Play Console exports reports to a Cloud Storage bucket (``pubsite_prod_…``; Download reports →
Financial → "Copy Cloud Storage URI"). Give a service account the *View financial data* and
*View app information* permissions in Play Console (Users and permissions) and paste its JSON key.

* ``earnings/earnings_YYYYMM_*.zip``: final figures per order (*Description* is the order id,
  GPA.…). "Charge" rows are gross, "Google fee" rows the commission; taxes are excluded.
  Refunds are "Charge refund" / "Google fee refund". Published after the month closes.
* ``sales/salesreport_YYYYMM.zip``: updated daily but without fees. Used for months whose
  earnings report is not published yet; those orders are stored as provisional
  (``gpsales:`` refs, fee estimated at Google's 15% service fee) and replaced by the earnings
  report once it appears.
* ``stats/installs/installs_<package>_YYYYMM_overview.csv`` (UTF-16): daily user installs.

A row is a subscription when it has a base plan, its product type says so (any case or spelling
of "subscription" / "subs", localized names, or 2), its order id carries a renewal suffix
(``GPA.…..0``), it has a subscription offer id, or its SKU / base plan names a billing period
("premium_monthly") and the product type does not say it is a one-time product. Column names are
matched ignoring case and spacing, because Play renames them now and then.

When the report still leaves a charge looking like a one-time purchase, the sync service compares
it with the app's SDK users (``apply_sdk_renewals``): an Android user whose store premium ends one
billing period after the charge day bought a subscription with that charge.

*Product Title* names the product ("All card packs (FlagFlip)"), not the app; only the app title in
its trailing parentheses is used as the app name, so a product name never matches another app.

Subscriber counts are not part of these exports, so they are derived from subscription charges:
each charge keeps one subscription active for its billing period (from the base plan / product
id: weekly, monthly, quarterly, half-yearly or yearly; otherwise the gap to the next charge of
the same order, or a month). The first charge of an order is a new subscription and a new paying
customer, except when it continues an order of the same product that ran out around that day: Google
gives a subscription a new order id now and then (a resubscription, a plan change, recovery from a
billing problem), which is neither a new subscription nor a lapse. MRR is net of Google's fee, the
same basis as App Store proceeds. Charges up to a year before the sync window are read so
subscriptions bought before it are still counted. RevenueCat, when linked to the same application,
replaces these estimates (see ``repositories.metrics.subscription_rows``).
"""

import csv
import io
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from urllib.parse import quote

import httpx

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
from app.integrations.google_auth import parse_service_account, service_account_token

STORAGE = "https://storage.googleapis.com/storage/v1/b"
PUBLISHER = "https://androidpublisher.googleapis.com/androidpublisher/v3"
PUBLISHER_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
MAX_REVIEW_PAGES = 25
SCOPE = "https://www.googleapis.com/auth/devstorage.read_only"
ESTIMATED_FEE = 0.15
# Subscriptions bought this long before the sync window can still be active inside it.
SUBSCRIPTION_LOOKBACK_DAYS = 366
SUBSCRIPTION_TYPES = {"subscription", "subscriptions", "subs", "sub", "2", "autorenewing", "autorenewable"}
# Localized names of "subscription" (Play Console reports follow the account language at times).
SUBSCRIPTION_WORDS = (
    "sub", "abonnement", "abonelik", "abun", "suscrip", "assinatura", "abbonament",
    "подпис", "абонем", "订阅", "訂閱", "定期購入", "구독", "اشتراك", "اشتراک", "מנוי",
)  # fmt: skip
# Product types that are explicitly not subscriptions.
ONE_TIME_TYPES = {"inapp", "inappproduct", "managed", "managedproduct", "onetime", "onetimeproduct",
                  "consumable", "nonconsumable", "paidapp"}  # fmt: skip
_INSTALLS_FILE = re.compile(r"installs_(.+)_\d{6}_overview\.csv$")
RENEWAL = re.compile(r"^(.+?)\.\.(\d+)$")  # GPA.1234-5678-9012-34567..3 = a renewal of GPA.1234-…
PERIODS = (7, 30, 91, 182, 365)
PERIOD_HINTS = (
    (re.compile(r"week|7d|1w"), 7),
    (re.compile(r"quarter|3m|90d"), 91),
    (re.compile(r"half|6m|semi"), 182),
    (re.compile(r"year|annual|12m|365d|1y"), 365),
    (re.compile(r"month|1m|30d"), 30),
)


def _months(start: date, end: date) -> list[str]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _epoch(v: dict | None) -> datetime | None:
    return datetime.fromtimestamp(int(v["seconds"])) if v and v.get("seconds") else None


def _parse_date(v: str) -> date | None:
    v = (v or "").strip()
    for fmt in ("%b %d, %Y", "%Y-%m-%d", "%d %b %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None


def _num(v: str | None) -> float:
    try:
        return float((v or "0").replace(",", ""))
    except ValueError:
        return 0.0


def _read_csv(raw: bytes) -> list[dict[str, str]]:
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            raw = z.read(name)
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def _norm(name: str) -> str:
    return name.lower().replace(" ", "").replace("_", "")


def _get(row: dict[str, str], *names: str) -> str:
    """Column value by any of ``names``, ignoring case and spacing."""
    for n in names:
        if row.get(n) is not None:
            return row[n].strip()
    norm = {_norm(k): v for k, v in row.items() if k}
    for n in names:
        v = norm.get(_norm(n))
        if v is not None:
            return v.strip()
    return ""


def _product_type(row: dict[str, str]) -> str | None:
    """Product type column: "subscription", "one_time" or None when it does not say."""
    raw = _get(row, "Product Type")
    t = re.sub(r"[\s_\-.]", "", raw.lower())
    if not t:
        return None
    if t in SUBSCRIPTION_TYPES or any(w in t for w in SUBSCRIPTION_WORDS):
        return "subscription"
    if t in ONE_TIME_TYPES or "inapp" in t or "onetime" in t:
        return "one_time"
    return None


def _is_subscription(row: dict[str, str], order: str) -> bool:
    if _get(row, "Base Plan ID", "Base plan", "Subscription Base Plan ID") or RENEWAL.match(order):
        return True
    ptype = _product_type(row)
    if ptype is not None:
        return ptype == "subscription"
    # Unknown product type: subscription offers and period-named SKUs ("pro_monthly") are subscriptions.
    # One-time products with purchase options have offers too, but then carry a purchase option id.
    if _get(row, "Offer ID", "Offer Id") and not _get(row, "Purchase Option ID", "Purchase option"):
        return True
    return _period_hint(_get(row, "Sku Id", "SKU ID")) is not None


def _renewed_orders(orders) -> set[str]:
    """Order ids that have a renewal (``X..0`` renews ``X``): their first charge was a subscription."""
    return {m.group(1) for o in orders if (m := RENEWAL.match(o))}


def _period_hint(*texts: str) -> int | None:
    """Billing period in days from a base plan / product id such as "premium-yearly"."""
    for text in texts:
        t = re.sub(r"[\s_\-.]", "", (text or "").lower())
        for pattern, days in PERIOD_HINTS:
            if t and pattern.search(t):
                return days
    return None


@dataclass
class _SubCharge:
    ref: str  # application_ref
    order: str  # order id without the renewal suffix
    day: date
    amount: float  # gross, in ``currency`` major units
    currency: str
    period: int | None
    net: float = 0.0  # after Google's fee
    product: str = ""  # SKU, to tell a continued subscription from a different one


def _charge(
    ref: str, order: str, day: date, amount: float, currency: str, period: int | None,
    net: float | None = None, product: str = "",
) -> _SubCharge:  # fmt: skip
    m = RENEWAL.match(order)
    return _SubCharge(
        ref, m.group(1) if m else order, day, amount, currency, period,
        amount if net is None else net, product,
    )  # fmt: skip


_TITLE_APP = re.compile(r"\(([^()]+)\)\s*$")


def _app_title(product_title: str) -> str | None:
    """The app name inside a report's product title: "All card packs (FlagFlip)" -> "FlagFlip"."""
    m = _TITLE_APP.search(product_title or "")
    return m.group(1).strip() if m else None


class GooglePlayConsoleAdapter(ProviderAdapter):
    provider_id = "google_play_console"
    display_name = "Google Play Console"
    description = "Earnings, fees, refunds, subscriptions and installs for your Android apps."
    capabilities = ("revenue", "subscriptions", "app_analytics", "reviews")
    reports_stores = ("google_play",)
    # Reports are monthly files, so a year of history costs a dozen downloads.
    initial_backfill_days = 366
    docs_url = "https://support.google.com/googleplay/android-developer/answer/6135870"
    credential_fields = (
        CredentialField(
            "service_account_json",
            "Service account JSON key",
            True,
            "Service account invited in Play Console with 'View financial data' permission.",
            True,
        ),
        CredentialField(
            "bucket_id",
            "Reports bucket ID",
            False,
            "From the Cloud Storage URI: gs://pubsite_prod_…/ → pubsite_prod_…",
        ),
    )

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        creds["bucket_id"] = creds["bucket_id"].removeprefix("gs://").strip("/").split("/")[0]
        parse_service_account(creds["service_account_json"])
        return creds

    def _auth(self, http, creds) -> dict[str, str]:
        token = service_account_token(http, creds["service_account_json"], SCOPE, "Google Play")
        return {"Authorization": f"Bearer {token}"}

    def _list(self, http, headers, bucket: str, prefix: str) -> list[str]:
        names, page = [], None
        while True:
            params = {"prefix": prefix, "fields": "items(name),nextPageToken"}
            if page:
                params["pageToken"] = page
            resp = http.get(f"{STORAGE}/{bucket}/o", params=params, headers=headers)
            if resp.status_code == 404:
                raise InvalidCredentials(f"Bucket {bucket} was not found.")
            raise_for_provider(resp, "Google Cloud Storage")
            body = resp.json()
            names += [i["name"] for i in body.get("items", [])]
            page = body.get("nextPageToken")
            if not page:
                return names

    def _download(self, http, headers, bucket: str, name: str) -> bytes:
        resp = http.get(
            f"{STORAGE}/{bucket}/o/{quote(name, safe='')}", params={"alt": "media"}, headers=headers
        )
        raise_for_provider(resp, "Google Cloud Storage")
        return resp.content

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        headers = self._auth(http, credentials)
        resp = http.get(
            f"{STORAGE}/{credentials['bucket_id']}/o",
            params={"maxResults": 1, "prefix": "earnings/"},
            headers=headers,
        )
        if resp.status_code == 404:
            raise InvalidCredentials(f"Bucket {credentials['bucket_id']} was not found.")
        raise_for_provider(resp, "Google Cloud Storage")

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        headers = self._auth(http, credentials)
        bucket = credentials["bucket_id"]
        result = FetchResult()
        charges: list[_SubCharge] = []
        install_files = self._list(http, headers, bucket, "stats/installs/installs_")
        window = set(_months(start, end))
        for month in _months(start - timedelta(days=SUBSCRIPTION_LOOKBACK_DAYS), end):
            emit = month in window  # earlier months only feed the subscription history
            earnings = self._list(http, headers, bucket, f"earnings/earnings_{month}")
            if earnings:
                for name in earnings:
                    rows = _read_csv(self._download(http, headers, bucket, name))
                    self._earnings(rows, start, end, result, charges, emit)
                if emit:
                    y, m = int(month[:4]), int(month[4:])
                    first = date(y, m, 1)
                    last = (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)
                    result.supersede.append(("gpsales:", first, last))
            else:
                for name in self._list(http, headers, bucket, f"sales/salesreport_{month}"):
                    rows = _read_csv(self._download(http, headers, bucket, name))
                    self._sales(rows, start, end, result, charges, emit)
            if emit:
                for name in install_files:
                    if name.endswith(f"_{month}_overview.csv"):
                        self._installs(
                            _read_csv(self._download(http, headers, bucket, name)), start, end, result
                        )
        # Google writes an installs file for every app in the account, so each package seen there
        # becomes an application even before it has installs or sales in this window.
        for name in install_files:
            m = _INSTALLS_FILE.search(name)
            if m:
                self._app(result, m.group(1), None)
        self._reviews(http, credentials, result)
        result.context.update(gp_charges=charges, gp_window=(start, end))
        derive_subscriptions(charges, start, end, result)
        return result

    # ---------------------------------------------------------------- reviews
    def _publisher(self, http, creds) -> dict[str, str]:
        token = service_account_token(
            http, creds["service_account_json"], PUBLISHER_SCOPE, "Google Play Developer API"
        )
        return {"Authorization": f"Bearer {token}"}

    def _reviews(self, http, creds, result: FetchResult) -> None:
        """Reviews with text of the last week, which is all Google serves; DevPulse keeps them.

        Needs the Google Play Android Developer API and the "Reply to reviews" permission. Without
        them the sync still succeeds and only says why there are no reviews."""
        try:
            headers = self._publisher(http, creds)
        except (ProviderError, httpx.HTTPError) as e:
            result.notes.append(f"Google Play reviews are unavailable: {e}")
            return
        for ref in list(result.apps):
            package = ref.removeprefix("gp:")
            token = None
            for _ in range(MAX_REVIEW_PAGES):
                try:
                    resp = http.get(
                        f"{PUBLISHER}/applications/{package}/reviews",
                        params={"maxResults": 100, **({"token": token} if token else {})},
                        headers=headers,
                    )
                    if resp.status_code == 404:
                        break  # an app that is no longer published
                    raise_for_provider(resp, "Google Play Developer API")
                except (ProviderError, httpx.HTTPError) as e:
                    result.notes.append(f"Google Play reviews are unavailable: {e}")
                    return
                body = resp.json()
                for r in body.get("reviews") or []:
                    user = dev = None
                    for c in r.get("comments") or []:
                        user = c.get("userComment") or user
                        dev = c.get("developerComment") or dev
                    if not user:
                        continue
                    result.reviews.append(
                        NormalizedReview(
                            application_ref=ref,
                            external_id=str(r["reviewId"]),
                            rating=int(user.get("starRating") or 0),
                            reviewed_at=_epoch(user.get("lastModified")) or datetime.now(),
                            body=(user.get("text") or "").strip(),
                            author=r.get("authorName") or "",
                            language=user.get("reviewerLanguage") or "",
                            app_version=user.get("appVersionName") or "",
                            reply=(dev or {}).get("text"),
                            replied_at=_epoch((dev or {}).get("lastModified")),
                        )
                    )
                token = (body.get("tokenPagination") or {}).get("nextPageToken")
                if not token:
                    break

    def reply_to_review(self, credentials, http, store_ref: str, review_id: str, text: str) -> None:
        resp = http.post(
            f"{PUBLISHER}/applications/{store_ref.removeprefix('gp:')}/reviews/{review_id}:reply",
            json={"replyText": text},
            headers=self._publisher(http, credentials),
        )
        raise_for_provider(resp, "Google Play Developer API")

    def _app(self, result: FetchResult, package: str, title: str | None) -> str:
        ref = f"gp:{package}"
        if ref not in result.apps or (title and result.apps[ref].name == package):
            result.apps[ref] = AppInfo(title or package, ("android",), package)
        return ref

    def _earnings(self, rows, start, end, result: FetchResult, charges: list[_SubCharge], emit: bool) -> None:
        orders: dict[tuple[str, bool], dict] = {}
        purchases = result.context.setdefault("gp_purchases", [])
        for r in rows:
            day = _parse_date(_get(r, "Transaction Date"))
            if day is None or day > end:
                continue
            ttype = _get(r, "Transaction Type").lower()
            refund = "refund" in ttype
            order = _get(r, "Description")
            o = orders.setdefault(
                (order, refund),
                {
                    "day": day,
                    "pkg": _get(r, "Product id", "Package Name"),
                    "title": _app_title(_get(r, "Product Title")),
                    "sku": _get(r, "Sku Id", "SKU ID"),
                    "cur": (_get(r, "Merchant Currency") or "USD").upper(),
                    "sub": False,
                    "period": None,
                    "charge": 0.0,
                    "fee": 0.0,
                },
            )
            o["pkg"] = o["pkg"] or _get(r, "Product id", "Package Name")
            o["title"] = o["title"] or _app_title(_get(r, "Product Title"))
            o["sub"] = o["sub"] or _is_subscription(r, order)
            o["period"] = o["period"] or _period_hint(_get(r, "Base Plan ID"), _get(r, "Sku Id", "SKU ID"))
            amount = _num(_get(r, "Amount (Merchant Currency)"))
            if ttype.startswith("charge"):
                o["charge"] += amount
            elif ttype.startswith("google fee"):
                o["fee"] += amount
        renewed = _renewed_orders(order for order, _ in orders)
        for (order, refund), o in orders.items():
            if not o["charge"] and not o["fee"]:
                continue
            o["sub"] = o["sub"] or order in renewed
            ref = self._app(result, o["pkg"], o["title"])
            net = o["charge"] + o["fee"]  # Google fee rows are negative
            if o["sub"] and not refund and o["charge"] > 0:
                charges.append(
                    _charge(ref, order, o["day"], o["charge"], o["cur"], o["period"], net, o["sku"])
                )
            elif not refund and o["charge"] > 0:
                purchases.append(_charge(ref, order, o["day"], o["charge"], o["cur"], None, net, o["sku"]))
            if not emit or not (start <= o["day"] <= end):
                continue
            mu = 10 ** minor_unit(o["cur"])
            kind = "refund" if refund else ("subscription" if o["sub"] else "purchase")
            result.revenue.append(
                NormalizedRevenue(
                    application_ref=ref,
                    store="google_play",
                    kind=kind,
                    transaction_ref=f"{order}:refund" if refund else order,
                    occurred_on=o["day"],
                    amount_minor=round(abs(o["charge"]) * mu),
                    # Google fee rows are negative on charges and positive on refunds.
                    fee_minor=round(-o["fee"] * mu) if not refund else -round(abs(o["fee"]) * mu),
                    currency=o["cur"],
                )
            )

    def _sales(self, rows, start, end, result: FetchResult, charges: list[_SubCharge], emit: bool) -> None:
        emitted = False
        purchases = result.context.setdefault("gp_purchases", [])
        renewed = _renewed_orders(_get(r, "Order Number") for r in rows)
        for r in rows:
            day = _parse_date(_get(r, "Order Charged Date"))
            if day is None or day > end:
                continue
            status = _get(r, "Financial Status").lower()
            if status not in ("charged", "refund", "refunded", "partial refund"):
                continue
            cur = (_get(r, "Currency of Sale") or "USD").upper()
            mu = 10 ** minor_unit(cur)
            gross = abs(_num(_get(r, "Item Price")))
            refund = status != "charged"
            ref = self._app(
                result, _get(r, "Product ID", "Package Name"), _app_title(_get(r, "Product Title"))
            )
            order = _get(r, "Order Number")
            sub = _is_subscription(r, order) or order in renewed
            sku = _get(r, "SKU ID", "Sku Id")
            net = gross * (1 - ESTIMATED_FEE)
            if sub and not refund and gross > 0:
                period = _period_hint(_get(r, "Base Plan ID"), sku)
                charges.append(_charge(ref, order, day, gross, cur, period, net, sku))
            elif not refund and gross > 0:
                purchases.append(_charge(ref, order, day, gross, cur, None, net, sku))
            if not emit or not (start <= day <= end):
                continue
            emitted = True
            fee = round(gross * ESTIMATED_FEE * mu)
            result.revenue.append(
                NormalizedRevenue(
                    application_ref=ref,
                    store="google_play",
                    kind="refund" if refund else ("subscription" if sub else "purchase"),
                    transaction_ref=f"gpsales:{order}{':refund' if refund else ''}",
                    occurred_on=day,
                    amount_minor=round(gross * mu),
                    fee_minor=-fee if refund else fee,
                    currency=cur,
                )
            )
        if emitted:
            result.notes.append(
                "Google Play sales reports have no fees; a 15% fee is estimated until earnings arrive."
            )

    def _installs(self, rows, start, end, result: FetchResult) -> None:
        for r in rows:
            day = _parse_date(_get(r, "Date"))
            if day is None or not (start <= day <= end):
                continue
            ref = self._app(result, _get(r, "Package Name"), None)
            installs = _get(r, "Daily User Installs") or _get(r, "Install events") or "0"
            result.analytics.append(NormalizedAnalyticsDay(ref, day, downloads=int(_num(installs))))


def derive_subscriptions(charges: list[_SubCharge], start: date, end: date, result: FetchResult) -> None:
    """Daily active subscriptions, new subscriptions, lapses and MRR derived from charges.

    Rows are emitted per (app, currency); the sync service merges currencies per day."""
    if not charges:
        return
    # The same order can appear in both an earnings and a sales report: keep one charge per day.
    unique = {(c.ref, c.order, c.day): c for c in charges}
    by_order: dict[tuple[str, str], list[_SubCharge]] = defaultdict(list)
    for c in unique.values():
        by_order[(c.ref, c.order)].append(c)
    _join_continued_orders(by_order)
    last_day = min(end, date.today())
    # (app, currency) -> day -> [active, new, lapsed, mrr in minor units]
    days: dict[tuple[str, str], dict[date, list[float]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0, 0, 0.0])
    )
    new_customers: dict[tuple[str, date], int] = defaultdict(int)
    for (ref, _order), items in by_order.items():
        items.sort(key=lambda c: c.day)
        for i, c in enumerate(items):
            nxt = items[i + 1] if i + 1 < len(items) else None
            period = _charge_period(items, i)
            # A charge pays until the next one (earlier after a plan change, later after a grace period).
            covered_until = (
                nxt.day - timedelta(days=1) if nxt is not None else c.day + timedelta(days=period - 1)
            )
            per_day = days[(ref, c.currency)]
            mrr = c.net * 30 / period * 10 ** minor_unit(c.currency)
            d = max(c.day, start)
            while d <= min(covered_until, last_day):
                per_day[d][0] += 1
                per_day[d][3] += mrr
                d += timedelta(days=1)
            if i == 0 and start <= c.day <= last_day:
                per_day[c.day][1] += 1
                new_customers[(ref, c.day)] += 1
            lapsed = covered_until + timedelta(days=1)
            if nxt is None and start <= lapsed <= last_day:
                per_day[lapsed][2] += 1
    for (ref, currency), per_day in days.items():
        d = start
        while d <= last_day:
            active, new, lapsed, mrr = per_day.get(d, (0, 0, 0, 0.0))
            result.subscriptions.append(
                NormalizedSubscriptionDay(ref, d, int(active), int(new), int(lapsed), round(mrr), currency)
            )
            d += timedelta(days=1)
    for (ref, d), n in new_customers.items():
        result.analytics.append(NormalizedAnalyticsDay(ref, d, new_customers=n))


# A new order of the same product starting this close to the day the previous order ran out
# continues it (a few days early: billing time zones; a week late: grace period, billing retry).
# Further from that day it is another subscriber, even for the same product.
CONTINUE_EARLY_DAYS = 3
CONTINUE_DAYS = 7


def _charge_period(items: list[_SubCharge], i: int) -> int:
    c, nxt = items[i], items[i + 1] if i + 1 < len(items) else None
    if c.period is not None:
        return c.period
    if nxt is not None:
        gap = (nxt.day - c.day).days
        return min(PERIODS, key=lambda p: abs(p - gap))
    return 30


def _join_continued_orders(by_order: dict[tuple[str, str], list[_SubCharge]]) -> None:
    """Merge an order into the earlier order of the same app and product it continues.

    Google gives a subscription a new order id when it is bought again, changes plan or recovers
    from a billing problem. Without the purchase token the reports only show this as one order
    ending and another starting: counted apart, that is a lapse plus a new subscription."""
    for items in by_order.values():
        items.sort(key=lambda c: c.day)
    keys = sorted(by_order, key=lambda k: by_order[k][0].day)
    merged: set[tuple[str, str]] = set()
    for key in keys:
        if key in merged:
            continue
        while True:
            items = by_order[key]
            last = items[-1]
            ends = last.day + timedelta(days=_charge_period(items, len(items) - 1))
            nxt = next(
                (
                    k
                    for k in keys
                    if k != key
                    and k not in merged
                    and k[0] == key[0]
                    and by_order[k][0].product == last.product
                    and max(last.day + timedelta(days=1), ends - timedelta(days=CONTINUE_EARLY_DAYS))
                    <= by_order[k][0].day
                    <= ends + timedelta(days=CONTINUE_DAYS)
                ),
                None,
            )
            if nxt is None:
                break
            items.extend(by_order[nxt])
            items.sort(key=lambda c: c.day)
            merged.add(nxt)
    for k in merged:
        del by_order[k]


# Days between a subscription charge and the end of the period it pays for: (period, lowest, highest).
# Wide enough for month lengths and time zones, narrow enough not to match unrelated purchases.
PERIOD_WINDOWS = ((7, 6, 8), (30, 27, 32), (91, 88, 94), (182, 178, 186), (365, 362, 368))


def apply_sdk_renewals(result: FetchResult, expiries: dict[str, list[date]]) -> int:
    """Reclassify one-time charges that SDK users show to be subscriptions; returns how many.

    ``expiries``: application_ref -> the store premium end days of the app's Android users. A charge
    whose day is one billing period before such an end day bought that subscription (each end day
    explains one charge, the closest). Subscriber counts are then derived again with these charges.
    """
    purchases: list[_SubCharge] = result.context.get("gp_purchases") or []
    charges: list[_SubCharge] | None = result.context.get("gp_charges")
    if charges is None or not purchases or not any(expiries.values()):
        return 0
    left = {ref: sorted(days) for ref, days in expiries.items()}
    known = {(c.ref, c.order) for c in charges}
    matched: list[_SubCharge] = []
    candidates = []
    for p in purchases:
        for i, end_day in enumerate(left.get(p.ref, ())):
            delta = (end_day - p.day).days
            for period, lo, hi in PERIOD_WINDOWS:
                if lo <= delta <= hi:
                    candidates.append((abs(delta - period), p, i, period))
    used_ends: set[tuple[str, int]] = set()
    used_orders: set[tuple[str, str]] = set()
    for _dist, p, i, period in sorted(candidates, key=lambda c: (c[0], c[1].day)):
        if (p.ref, i) in used_ends or (p.ref, p.order) in used_orders or (p.ref, p.order) in known:
            continue
        used_ends.add((p.ref, i))
        used_orders.add((p.ref, p.order))
        matched.append(replace(p, period=period))
    if not matched:
        return 0
    orders = {m.order for m in matched}
    result.revenue = [
        replace(r, kind="subscription")
        if r.kind == "purchase" and r.transaction_ref.removeprefix("gpsales:") in orders
        else r
        for r in result.revenue
    ]
    charges.extend(matched)
    start, end = result.context["gp_window"]
    # Derive again: drop the subscription days and new-customer counts derived before.
    result.subscriptions = []
    result.analytics = [a for a in result.analytics if not (a.new_customers and not a.downloads)]
    derive_subscriptions(charges, start, end, result)
    return len(matched)
