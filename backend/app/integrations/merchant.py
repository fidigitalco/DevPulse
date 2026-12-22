"""Web sales through a merchant of record: Paddle Billing and Lemon Squeezy.

A merchant of record sells to the customer, collects and pays the sales tax, and pays you the rest.
Gross revenue here is therefore the price *without* tax, and the fee is the merchant's own.

Each product becomes an application (its prices or variants are the plans of that app); link it to
an existing application on the Integrations page when the app also sells in a store.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx

from app.integrations.base import (
    AppInfo,
    CredentialField,
    FetchResult,
    InvalidCredentials,
    NormalizedRevenue,
    NormalizedSubscriptionDay,
    ProviderAdapter,
    raise_for_provider,
)

INTERVAL_MONTHS = {"day": 12 / 365, "week": 12 / 52, "month": 1, "year": 12}
MAX_PAGES = 1000
# Refunds are looked for on sales up to this much older than the window.
REFUND_LOOKBACK_DAYS = 90


def _day(v: str | None) -> date | None:
    if not v:
        return None
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return (d.astimezone(UTC) if d.tzinfo else d).date()


@dataclass(frozen=True)
class _Sub:
    ref: str
    began: date
    ended: date | None
    mrr: int
    currency: str


def _snapshots(subs: list[_Sub], start: date, end: date, result: FetchResult) -> None:
    """Rebuild daily active, new and cancelled counts from each subscription's first and last day.
    MRR uses today's price of each subscription, so it is an approximation for past price changes."""
    groups: dict[tuple[str, str], list[_Sub]] = defaultdict(list)
    for s in subs:
        groups[(s.ref, s.currency)].append(s)
    for (ref, currency), items in groups.items():
        d = start
        while d <= end:
            active = [s for s in items if s.began <= d and (s.ended is None or s.ended > d)]
            result.subscriptions.append(
                NormalizedSubscriptionDay(
                    application_ref=ref,
                    day=d,
                    active=len(active),
                    new=sum(s.began == d for s in items),
                    cancellations=sum(s.ended == d for s in items),
                    mrr_minor=sum(s.mrr for s in active),
                    currency=currency,
                )
            )
            d += timedelta(days=1)


class PaddleAdapter(ProviderAdapter):
    provider_id = "paddle"
    display_name = "Paddle"
    description = "Web sales, refunds, Paddle fees and subscriptions (Paddle Billing)."
    capabilities = ("revenue", "subscriptions")
    reports_stores = ("paddle",)
    docs_url = "https://developer.paddle.com/api-reference/about/api-keys"
    demo_supported = False
    credential_fields = (
        CredentialField(
            "api_key",
            "API key",
            True,
            "Developer tools → Authentication. Read access to transactions, adjustments, subscriptions "
            "and products is enough.",
        ),
    )

    @staticmethod
    def _base(creds: dict[str, str]) -> str:
        sandbox = creds["api_key"].startswith("pdl_sdbx_")
        return "https://sandbox-api.paddle.com" if sandbox else "https://api.paddle.com"

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        if creds["api_key"].startswith(("live_", "test_")):
            raise InvalidCredentials("This is a client-side token. Create an API key (pdl_live_apikey_…).")
        return creds

    def _get(self, http, creds, path: str, params: dict | None = None) -> dict:
        resp = http.get(
            f"{self._base(creds)}{path}",
            params=params,
            headers={"Authorization": f"Bearer {creds['api_key']}", "Paddle-Version": "1"},
        )
        raise_for_provider(resp, "Paddle")
        return resp.json()

    def _list(self, http, creds, path: str, params: dict) -> Iterator[dict]:
        params = dict(params)
        for _ in range(MAX_PAGES):
            body = self._get(http, creds, path, params)
            data = body.get("data") or []
            yield from data
            if not data or not ((body.get("meta") or {}).get("pagination") or {}).get("has_more"):
                return
            params["after"] = data[-1]["id"]

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        for path in ("/transactions", "/adjustments", "/subscriptions"):  # each has its own permission
            self._get(http, credentials, path, {"per_page": 1})

    # ----------------------------------------------------------------- mapping
    @staticmethod
    def _app(result: FetchResult, obj: dict) -> str:
        """The application a transaction or subscription belongs to: its first product, or the
        ``devpulse_app`` value in its custom data."""
        custom = (obj.get("custom_data") or {}).get("devpulse_app")
        if custom:
            ref = f"paddle:app:{custom}"
            result.apps.setdefault(ref, AppInfo(str(custom), ("web",), str(custom)))
            return ref
        lines = (obj.get("details") or {}).get("line_items") or obj.get("items") or []
        for line in lines:
            product = line.get("product") or {}
            pid = product.get("id") or (line.get("price") or {}).get("product_id")
            if pid:
                ref = f"paddle:{pid}"
                name = product.get("name")
                if name or ref not in result.apps:
                    result.apps[ref] = AppInfo(name or f"Paddle {pid}", ("web",))
                return ref
        result.apps.setdefault("paddle:account", AppInfo("Paddle", ("web",)))
        return "paddle:account"

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        result = FetchResult()
        sold: dict[str, tuple[str, str]] = {}  # transaction id -> (application, currency)
        params = {
            "status": "completed,paid",
            "billed_at[GTE]": f"{start.isoformat()}T00:00:00Z",
            "billed_at[LT]": f"{(end + timedelta(days=1)).isoformat()}T00:00:00Z",
            "per_page": 30,
        }
        for t in self._list(http, credentials, "/transactions", params):
            totals = (t.get("details") or {}).get("totals") or {}
            net_of_tax = int(totals.get("total") or 0) - int(totals.get("tax") or 0)
            day = _day(t.get("billed_at") or t.get("created_at"))
            ref, currency = self._app(result, t), t.get("currency_code") or "USD"
            sold[t["id"]] = (ref, currency)
            if net_of_tax <= 0 or day is None:
                continue  # free trials and card updates are zero-value transactions
            result.revenue.append(
                NormalizedRevenue(
                    application_ref=ref,
                    store="paddle",
                    kind="subscription" if t.get("subscription_id") else "purchase",
                    transaction_ref=f"paddle:{t['id']}",
                    occurred_on=day,
                    amount_minor=net_of_tax,
                    fee_minor=int(totals.get("fee") or 0),
                    currency=currency,
                )
            )
        self._refunds(http, credentials, start, end, result, sold)
        self._subscriptions(http, credentials, start, end, result)
        return result

    def _refunds(self, http, creds, start: date, end: date, result: FetchResult, sold: dict) -> None:
        # Newest first (the default order), and there is no date filter: stop at the window's start.
        params = {"action": "refund,chargeback", "status": "approved", "per_page": 50}
        for a in self._list(http, creds, "/adjustments", params):
            day = _day(a.get("created_at"))
            if day is None or day > end:
                continue
            if day < start:
                return
            tid = a["transaction_id"]
            if tid not in sold:
                t = self._get(http, creds, f"/transactions/{tid}").get("data") or {}
                sold[tid] = (self._app(result, t), t.get("currency_code") or a.get("currency_code") or "USD")
            totals = a.get("totals") or {}
            amount = abs(int(totals.get("total") or 0)) - abs(int(totals.get("tax") or 0))
            # What the refund took from the balance; the rest is the fee Paddle gave back.
            taken = abs(int(totals["earnings"])) if totals.get("earnings") not in (None, "") else amount
            if amount > 0:
                result.revenue.append(
                    NormalizedRevenue(
                        application_ref=sold[tid][0],
                        store="paddle",
                        kind="refund",
                        transaction_ref=f"paddle:{a['id']}",
                        occurred_on=day,
                        amount_minor=amount,
                        fee_minor=taken - amount,
                        currency=a.get("currency_code") or sold[tid][1],
                    )
                )

    def _subscriptions(self, http, creds, start: date, end: date, result: FetchResult) -> None:
        subs = []
        params = {"status": "active,past_due,paused,canceled", "per_page": 200}
        for s in self._list(http, creds, "/subscriptions", params):
            began = _day(s.get("first_billed_at"))
            if began is None:
                continue  # never paid
            ended = _day(
                s.get("canceled_at") or (s.get("paused_at") if s.get("status") == "paused" else None)
            )
            mrr = 0.0
            for item in s.get("items") or []:
                price = item.get("price") or {}
                cycle = price.get("billing_cycle") or s.get("billing_cycle") or {}
                if not item.get("recurring", True) or not cycle:
                    continue
                months = INTERVAL_MONTHS.get(cycle.get("interval"), 1) * int(cycle.get("frequency") or 1)
                unit = int((price.get("unit_price") or {}).get("amount") or 0)
                mrr += unit * int(item.get("quantity") or 1) / months
            subs.append(_Sub(self._app(result, s), began, ended, round(mrr), s.get("currency_code") or "USD"))
        _snapshots(subs, start, end, result)


class LemonSqueezyAdapter(ProviderAdapter):
    provider_id = "lemon_squeezy"
    display_name = "Lemon Squeezy"
    description = "Web sales, refunds and subscriptions of your Lemon Squeezy store."
    capabilities = ("revenue", "subscriptions")
    reports_stores = ("lemon_squeezy",)
    docs_url = "https://docs.lemonsqueezy.com/guides/developer-guide/getting-started"
    demo_supported = False
    API = "https://api.lemonsqueezy.com/v1"
    # The API reports no fee. This is the published rate; shown as an estimate on the Revenue page.
    FEE_RATE, FEE_FIXED_USD = 0.05, 50
    credential_fields = (
        CredentialField("api_key", "API key", True, "Lemon Squeezy → Settings → API. Use a live mode key."),
        CredentialField(
            "store_id",
            "Store ID",
            False,
            "Settings → Stores, without the #. Leave empty to read every store.",
            optional=True,
        ),
    )

    def _get(self, http, creds, path: str, params: dict | None = None) -> dict:
        resp = http.get(
            f"{self.API}{path}",
            params=params,
            headers={"Authorization": f"Bearer {creds['api_key']}", "Accept": "application/vnd.api+json"},
        )
        raise_for_provider(resp, "Lemon Squeezy")
        return resp.json()

    def clean_credentials(self, credentials: dict[str, str]) -> dict[str, str]:
        creds = super().clean_credentials(credentials)
        if creds.get("store_id"):
            creds["store_id"] = creds["store_id"].lstrip("#")
            if not creds["store_id"].isdigit():
                raise InvalidCredentials("The store ID is a number.")
        return creds

    def _list(self, http, creds, path: str, since: date | None = None) -> Iterator[dict]:
        """Items of a list, newest first. ``since`` stops after a page that is older as a whole."""
        for page in range(1, MAX_PAGES):
            params = {"page[number]": page, "page[size]": 100}
            if creds.get("store_id"):
                params["filter[store_id]"] = creds["store_id"]
            body = self._get(http, creds, path, params)
            data = [d for d in body.get("data") or [] if not (d.get("attributes") or {}).get("test_mode")]
            yield from data
            days = [_day((d.get("attributes") or {}).get("created_at")) for d in body.get("data") or []]
            last = ((body.get("meta") or {}).get("page") or {}).get("lastPage") or 1
            if not days or page >= last:
                return
            if since is not None and all(d is not None and d < since for d in days):
                return

    def validate_credentials(self, credentials: dict[str, str], http: httpx.Client) -> None:
        if credentials.get("store_id"):
            self._get(http, credentials, f"/stores/{credentials['store_id']}")
        else:
            self._get(http, credentials, "/users/me")

    # ----------------------------------------------------------------- mapping
    @staticmethod
    def _app(result: FetchResult, product_id, name: str | None) -> str:
        ref = f"lemon:{product_id or 'store'}"
        result.apps.setdefault(ref, AppInfo(name or "Lemon Squeezy", ("web",)))
        return ref

    def _sale(self, result, *, ref: str, kind: str, key: str, a: dict, start: date, end: date) -> None:
        total, tax = int(a.get("total") or 0), int(a.get("tax") or 0)
        amount, currency = total - tax, str(a.get("currency") or "USD").upper()
        sold, status = _day(a.get("created_at")), a.get("status")
        if amount <= 0 or status in ("pending", "failed", "void", "fraudulent"):
            return
        # 50 cents in the order's currency, through the order's own exchange rate.
        rate = total / int(a["total_usd"]) if a.get("total_usd") else 1
        fee = round(amount * self.FEE_RATE + self.FEE_FIXED_USD * rate)
        if sold and start <= sold <= end:
            result.revenue.append(
                NormalizedRevenue(ref, "lemon_squeezy", kind, key, sold, amount, min(fee, amount), currency)
            )
        refunded_on = _day(a.get("refunded_at"))
        refunded = int(a.get("refunded_amount") or 0) or (total if a.get("refunded") else 0)
        if refunded and refunded_on and start <= refunded_on <= end:
            back = round(refunded * amount / total)  # without the tax part
            # Lemon Squeezy keeps its fee on refunds.
            result.revenue.append(
                NormalizedRevenue(
                    ref, "lemon_squeezy", "refund", f"{key}:refund", refunded_on, back, 0, currency
                )
            )

    def fetch(self, credentials, start: date, end: date, http: httpx.Client, fx=None) -> FetchResult:
        result = FetchResult()
        subs = list(self._list(http, credentials, "/subscriptions"))
        product_of: dict[str, tuple[object, str | None]] = {}
        subscription_orders: set[str] = set()
        for s in subs:
            a = s["attributes"]
            product_of[str(s["id"])] = (a.get("product_id"), a.get("product_name"))
            subscription_orders.add(str(a.get("order_id")))
        since = start - timedelta(days=REFUND_LOOKBACK_DAYS)
        for o in self._list(http, credentials, "/orders", since):
            a = o["attributes"]
            item = a.get("first_order_item") or {}
            ref = self._app(result, item.get("product_id"), item.get("product_name"))
            kind = "subscription" if str(o["id"]) in subscription_orders else "purchase"
            self._sale(result, ref=ref, kind=kind, key=f"lemon:order:{o['id']}", a=a, start=start, end=end)
        for inv in self._list(http, credentials, "/subscription-invoices", since):
            a = inv["attributes"]
            if a.get("billing_reason") == "initial":
                continue  # the first payment is the order itself
            ref = self._app(result, *product_of.get(str(a.get("subscription_id")), (None, None)))
            self._sale(
                result,
                ref=ref,
                kind="subscription",
                key=f"lemon:invoice:{inv['id']}",
                a=a,
                start=start,
                end=end,
            )
        self._subscriptions(http, credentials, subs, start, end, result)
        return result

    def _subscriptions(self, http, creds, subs: list[dict], start, end, result: FetchResult) -> None:
        monthly: dict[object, float] = {}  # price id -> amount per month
        currency_of: dict[object, str] = {}
        parsed = []
        for s in subs:
            a = s["attributes"]
            if a.get("status") == "on_trial":
                continue
            item = a.get("first_subscription_item") or {}
            price_id, store = item.get("price_id"), a.get("store_id")
            if price_id is not None and price_id not in monthly:
                p = self._get(http, creds, f"/prices/{price_id}")["data"]["attributes"]
                unit = p.get("renewal_interval_unit") or "month"
                months = INTERVAL_MONTHS.get(unit, 1) * int(p.get("renewal_interval_quantity") or 1)
                monthly[price_id] = int(p.get("unit_price") or 0) / months
            if store not in currency_of:
                st = self._get(http, creds, f"/stores/{store}")["data"]["attributes"]
                currency_of[store] = str(st.get("currency") or "USD").upper()
            began = _day(a.get("trial_ends_at") or a.get("created_at"))
            # Cancelled subscriptions stay paid until ends_at.
            ended = _day(a.get("ends_at")) if a.get("status") in ("cancelled", "expired", "unpaid") else None
            if a.get("status") in ("expired", "unpaid", "paused") and ended is None:
                ended = _day(a.get("updated_at"))
            if began is None or (ended is not None and ended <= began):
                continue
            mrr = round(monthly.get(price_id, 0) * int(item.get("quantity") or 1))
            ref = self._app(result, a.get("product_id"), a.get("product_name"))
            parsed.append(_Sub(ref, began, ended, mrr, currency_of[store]))
        _snapshots(parsed, start, end, result)
