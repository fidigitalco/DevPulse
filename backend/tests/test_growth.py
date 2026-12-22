"""Ad spend, mediation, merchants of record, store reviews and message channels (mocked APIs)."""

import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.integrations.apple_ads import AppleAdsAdapter
from app.integrations.base import InvalidCredentials
from app.integrations.google_ads import GoogleAdsAdapter
from app.integrations.mediation import AppLovinMaxAdapter, LevelPlayAdapter
from app.integrations.merchant import LemonSqueezyAdapter, PaddleAdapter
from app.integrations.meta_ads import MetaAdsAdapter, store_id
from app.models import AdCampaign, AdSpend, Integration, MessageChannel, StoreReview, Workspace
from app.services import channels
from app.services.spend_import import parse_day, parse_number
from tests.test_live import _ws, http, mock_client  # noqa: F401

TODAY = date.today()
D1, D2 = TODAY - timedelta(days=2), TODAY - timedelta(days=1)


def _pem() -> str:
    return (
        ec.generate_private_key(ec.SECP256R1())
        .private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        .decode()
    )


def _json(body, status=200):
    return httpx.Response(status, json=body)


def _fetch(adapter, creds, handler, start=D1, end=TODAY):
    creds = adapter.clean_credentials(creds)
    adapter.validate_credentials(creds, mock_client(handler))
    return adapter.fetch(creds, start, end, mock_client(handler))


# ---------------------------------------------------------------- ad platforms
APPLE = {"client_id": "SEARCHADS.a", "team_id": "SEARCHADS.a", "key_id": "k", "ad_account_id": "77"}


def apple_handler(req):
    if req.url.host == "appleid.apple.com":
        return _json({"access_token": "at"})
    assert req.headers["x-ap-context"] == "adAccountId=77"
    body = json.loads(req.content)
    if body["pagination"]["offset"]:
        return _json({"result": []})
    if req.url.path.endswith("/reports/apps/campaigns/query"):
        assert body["timeRange"]["granularity"] == "DAILY"
        days = [
            {"date": D1.isoformat(), "localSpend": {"amount": "12.341", "currency": "USD"},
             "impressions": 900, "taps": 30, "totalInstalls": 12},
            {"date": D2.isoformat(), "localSpend": {"amount": "0", "currency": "USD"}},
        ]  # fmt: skip
        return _json({"result": {"rows": [{"metadata": {"id": 5}, "granularMetrics": days}]}})
    if "filters" in body:
        return _json({"result": []})
    return _json({"result": [{"id": 5, "name": "Brand", "promotedObjectId": "123456"}]})


def test_apple_ads():
    r = _fetch(AppleAdsAdapter(), {**APPLE, "private_key": _pem()}, apple_handler)
    (s,) = r.spend  # days without spend or impressions are left out
    assert (s.day, s.spend_minor, s.clicks, s.installs) == (D1, 1234, 30, 12)
    assert r.campaigns["5"].store_ref == "123456" and r.campaigns["5"].name == "Brand"
    with pytest.raises(InvalidCredentials):
        AppleAdsAdapter().clean_credentials({**APPLE, "private_key": "nonsense"})


GOOGLE = {"client_id": "c", "client_secret": "s", "refresh_token": "r", "developer_token": "dev"}


def google_handler(req):
    if req.url.host == "oauth2.googleapis.com":
        return _json({"access_token": "at"})
    assert req.headers["developer-token"] == "dev"
    if req.url.path.endswith(":listAccessibleCustomers"):
        return _json({"resourceNames": ["customers/1112223333"]})
    query = json.loads(req.content)["query"]
    assert req.headers["login-customer-id"] == "1112223333"
    if "FROM customer_client" in query:
        return _json([{"results": [{"customerClient": {"id": "4445556666"}}]}])
    assert req.url.path.startswith("/v26/customers/4445556666/")
    row = {
        "campaign": {"id": "9", "name": "App", "appCampaignSetting": {"appId": "com.acme"}},
        "customer": {"currencyCode": "EUR"},
        "segments": {"date": D1.isoformat()},
        "metrics": {"costMicros": "12340000", "impressions": "100", "clicks": "7", "conversions": 3.0},
    }
    search = {**row, "campaign": {"id": "10", "name": "Search"}}
    return _json([{"results": [row]}, {"results": [search]}])


def test_google_ads_reads_the_clients_of_a_manager_account():
    r = _fetch(GoogleAdsAdapter(), GOOGLE, google_handler)
    app, search = r.spend
    assert (app.spend_minor, app.currency, app.clicks, app.installs) == (1234, "EUR", 7, 3)
    assert search.installs == 0  # a conversion of a search campaign is not an install
    assert r.campaigns["4445556666:9"].store_ref == "com.acme"
    named = {**GOOGLE, "customer_id": "444-555-6666"}
    assert len(_fetch(GoogleAdsAdapter(), named, google_handler).spend) == 2
    with pytest.raises(InvalidCredentials):
        GoogleAdsAdapter().clean_credentials({**GOOGLE, "developer_token": ""})


def test_meta_ads():
    def handler(req):
        assert req.headers["authorization"] == "Bearer tok" and "tok" not in str(req.url)
        if req.url.path.endswith("/adsets"):
            url = "http://itunes.apple.com/app/id987"
            return _json({"data": [{"campaign_id": "1", "promoted_object": {"object_store_url": url}}]})
        if req.url.path.endswith("/insights") and req.url.params.get("level"):
            page2 = req.url.params.get("after") == "c1"
            row = {
                "campaign_id": "1", "campaign_name": "Reels", "spend": "10.50", "impressions": "50",
                "clicks": "5", "account_currency": "USD",
                "date_start": (D2 if page2 else D1).isoformat(),
                "actions": [{"action_type": "omni_app_install", "value": "2"},
                            {"action_type": "mobile_app_install", "value": "2"}],
            }  # fmt: skip
            paging = {} if page2 else {"next": "https://x", "cursors": {"after": "c1"}}
            return _json({"data": [row], "paging": paging})
        return _json({"data": []})

    creds = {"ad_account_id": "act_12", "access_token": "tok"}
    r = _fetch(MetaAdsAdapter(), creds, handler)
    assert [(s.day, s.spend_minor, s.installs) for s in r.spend] == [(D1, 1050, 2), (D2, 1050, 2)]
    assert r.campaigns["1"].store_ref == "987"
    assert store_id("https://play.google.com/store/apps/details?id=com.a.b&hl=en") == "com.a.b"
    expired = {"error": {"code": 190, "message": "Session has expired"}}
    with pytest.raises(InvalidCredentials):
        _fetch(MetaAdsAdapter(), creds, lambda _r: _json(expired, 400))


def test_campaigns_follow_their_app_and_syncs_do_not_add_up(client, http):  # noqa: F811
    app_id = client.post(
        "/api/applications",
        json={"name": "Acme", "platforms": ["android"], "category": "Utilities", "bundle_id": "com.acme"},
    ).json()["id"]
    n_apps = len(client.get("/api/applications").json())
    http.handler = staticmethod(google_handler)
    r = client.post("/api/integrations/google_ads/connect", json={"credentials": GOOGLE})
    assert r.status_code == 200, r.text
    for _ in range(2):
        r = client.post("/api/integrations/google_ads/sync")
        assert r.status_code in (200, 202), r.text
    assert len(client.get("/api/applications").json()) == n_apps  # campaigns never create applications
    with SessionLocal() as db:
        rows = db.scalars(
            select(AdCampaign).where(AdCampaign.workspace_id == _ws(client), AdCampaign.provider == "google_ads")
        ).all()
        by_name = {c.name: c for c in rows}
        assert set(by_name) == {"App", "Search"}  # demo campaigns of the provider are gone
        assert by_name["App"].application_id == app_id and by_name["Search"].application_id is None
        spent = select(func.sum(AdSpend.spend_minor)).where(AdSpend.campaign_id == by_name["App"].id)
        assert db.scalar(spent) == 1234
        search_id = by_name["Search"].id
    # The user's own choice survives the next sync, also "no application".
    r = client.patch(f"/api/ad-spend/campaigns/{search_id}", json={"application_id": app_id})
    assert r.status_code == 200 and r.json()["application_id"] == app_id
    client.post("/api/integrations/google_ads/sync")
    with SessionLocal() as db:
        assert db.get(AdCampaign, search_id).application_id == app_id
    assert client.delete(f"/api/ad-spend/campaigns/{search_id}").status_code == 409
    page = client.get("/api/analytics/ad-spend", params={"preset": "7d"}).json()
    kpi = {k["key"]: k["value"] for k in page["kpis"]}
    assert kpi["after_ad_spend"] == kpi["net_revenue"] - kpi["ad_spend"]
    client.post("/api/integrations/google_ads/disconnect")


# ------------------------------------------------------------------- mediation
def test_mediation_adapters():
    def max_handler(req):
        rows = [
            {"day": D1.isoformat(), "application": "Acme", "package_name": "com.acme", "platform": "android",
             "network": n, "impressions": "100", "estimated_revenue": rev}
            for n, rev in (("ADMOB_BIDDING", "1.004"), ("APPLOVIN", "2.004"), ("UNITY", "0.004"))
        ]  # fmt: skip
        return _json({"code": 200, "results": rows})

    r = _fetch(AppLovinMaxAdapter(), {"report_key": "k"}, max_handler)
    by_net = {a.network: a for a in r.ads}
    assert by_net["admob"].earnings_minor == 100
    assert by_net[""].earnings_minor == 201 and by_net[""].impressions == 200  # rounded once

    def lp_handler(req):
        if req.url.path.endswith("/auth"):
            return httpx.Response(200, text='"a.b.c"')
        if req.url.path.endswith("/applications/v6"):
            return _json([{"appKey": "k1", "appName": "Acme", "platform": "iOS", "bundleId": "com.acme"}])
        row = {"date": D1.isoformat(), "appKey": "k1", "platform": "ios", "adNetwork": "Unity Ads",
               "revenue": 3.5, "impressions": 10, "clicks": 2}  # fmt: skip
        return _json({"data": [row], "totalResults": 1, "pageSize": 5000})

    r = _fetch(LevelPlayAdapter(), {"secret_key": "s", "refresh_token": "r"}, lp_handler)
    assert (r.ads[0].earnings_minor, r.ads[0].clicks) == (350, 2)
    assert r.apps["levelplay:k1"].bundle_id == "com.acme"


def test_admob_money_is_not_counted_twice(client, http):  # noqa: F811
    def handler(req):
        if req.url.host == "r.applovin.com":
            rows = [
                {"day": D1.isoformat(), "application": "M", "package_name": "com.m", "platform": "ios",
                 "network": n, "impressions": 10, "estimated_revenue": 5}
                for n in ("ADMOB_NETWORK", "UNITY")
            ]  # fmt: skip
            return _json({"code": 200, "results": rows})
        if req.url.host == "oauth2.googleapis.com":
            return _json({"access_token": "at"})
        if req.url.path == "/v1/accounts":
            return _json({"account": [{"name": "accounts/pub-7", "publisherId": "pub-7"}]})
        if req.url.path.endswith("networkReport:generate"):
            return _json([{"header": {}}])
        return _json({"name": "accounts/pub-7"})

    def earned() -> int:
        page = client.get("/api/analytics/advertising", params={"preset": "7d"}).json()
        return {b["key"]: b["value"] for b in page["breakdowns"]["networks"]}.get("applovin_max", 0)

    http.handler = staticmethod(handler)
    r = client.post("/api/integrations/applovin_max/connect", json={"credentials": {"report_key": "k"}})
    assert r.status_code == 200, r.text
    assert earned() == 1000
    creds = {"client_id": "cid", "client_secret": "cs", "refresh_token": "rt"}
    assert client.post("/api/integrations/admob/connect", json={"credentials": creds}).status_code == 200
    client.post("/api/integrations/applovin_max/sync")
    assert earned() == 500
    client.post("/api/integrations/admob/disconnect")
    client.post("/api/integrations/applovin_max/sync")
    assert earned() == 1000
    client.post("/api/integrations/applovin_max/disconnect")


# --------------------------------------------------------- merchants of record
def _iso(d: date) -> str:
    return datetime(d.year, d.month, d.day, 12, tzinfo=UTC).isoformat()


def test_paddle():
    old = TODAY - timedelta(days=200)

    def handler(req):
        path, q = req.url.path, req.url.params
        assert req.url.host == "api.paddle.com" and req.headers["authorization"].startswith("Bearer pdl_")

        def page(data, more=False):
            return _json({"data": data, "meta": {"pagination": {"has_more": more}}})

        item = [{"price": {"product_id": "pro_1"}, "quantity": 1}]
        details = {"line_items": [{"product": {"id": "pro_1", "name": "Desk"}}]}
        if path == "/transactions":
            if q.get("per_page") == "1":
                return page([])
            assert q["billed_at[GTE]"].startswith(D1.isoformat())
            t1 = {"id": "txn_1", "billed_at": _iso(D1), "currency_code": "USD", "items": item,
                  "details": {**details, "totals": {"total": "1200", "tax": "200", "fee": "110"}}}  # fmt: skip
            t2 = {"id": "txn_2", "billed_at": _iso(D2), "currency_code": "USD", "subscription_id": "sub_1",
                  "items": item, "details": {**details, "totals": {"total": "900", "tax": "0", "fee": "95"}}}  # fmt: skip
            return page([t2]) if q.get("after") == "txn_1" else page([t1], more=True)
        if path == "/transactions/txn_0":
            return _json({"data": {"id": "txn_0", "currency_code": "USD", "items": item, "details": details}})
        if path == "/adjustments":
            new = {"id": "adj_2", "transaction_id": "txn_0", "created_at": _iso(D2), "currency_code": "USD",
                   "totals": {"total": "600", "tax": "100", "earnings": "480"}}  # fmt: skip
            return page([new, {"id": "adj_1", "transaction_id": "gone", "created_at": _iso(old)}], more=True)
        assert path == "/subscriptions"
        price = {"product_id": "pro_1", "unit_price": {"amount": "12000", "currency_code": "USD"},
                 "billing_cycle": {"interval": "year", "frequency": 1}}  # fmt: skip
        sub = {"id": "sub_1", "status": "active", "first_billed_at": _iso(D2), "currency_code": "USD",
               "items": [{"price": price, "quantity": 2, "recurring": True}]}  # fmt: skip
        trial = {"id": "sub_2", "status": "active", "first_billed_at": None, "items": []}
        return page([sub, trial])

    r = _fetch(PaddleAdapter(), {"api_key": "pdl_live_apikey_x"}, handler)
    got = {x.transaction_ref: (x.kind, x.amount_minor, x.fee_minor) for x in r.revenue}
    assert got == {
        "paddle:txn_1": ("purchase", 1000, 110),
        "paddle:txn_2": ("subscription", 900, 95),
        "paddle:adj_2": ("refund", 500, -20),
    }
    assert r.apps["paddle:pro_1"].name == "Desk"
    snap = {s.day: (s.active, s.new, s.mrr_minor) for s in r.subscriptions}
    assert snap[D1] == (0, 0, 0) and snap[D2] == (1, 1, 2000) and snap[TODAY] == (1, 0, 2000)


def test_lemon_squeezy():
    def handler(req):
        path = req.url.path.removeprefix("/v1")

        def page(items):
            return _json({"data": items, "meta": {"page": {"lastPage": 1}}})

        def order(oid, **a):
            base = {"created_at": _iso(D1), "status": "paid", "currency": "USD", "total": 1200, "tax": 200,
                    "total_usd": 1200, "first_order_item": {"product_id": 3, "product_name": "Kit"}}  # fmt: skip
            return {"id": oid, "attributes": {**base, **a}}

        if path == "/users/me":
            return _json({"data": {}})
        if path == "/orders":
            return page([
                order("1"),
                order("2", total=1000, tax=0, total_usd=1000),
                order("3", test_mode=True),
                order("4", created_at=_iso(TODAY - timedelta(days=40)), refunded=True,
                      refunded_amount=600, refunded_at=_iso(D2)),
            ])  # fmt: skip
        if path == "/subscription-invoices":
            inv = {"created_at": _iso(D2), "status": "paid", "currency": "USD", "total": 1000, "tax": 0,
                   "total_usd": 1000, "subscription_id": 8}  # fmt: skip
            return page([
                {"id": "20", "attributes": {**inv, "billing_reason": "initial"}},
                {"id": "21", "attributes": {**inv, "billing_reason": "renewal"}},
            ])  # fmt: skip
        if path == "/subscriptions":
            sub = {"order_id": 2, "product_id": 3, "product_name": "Kit", "status": "active", "store_id": 1,
                   "created_at": _iso(D1), "first_subscription_item": {"price_id": 5, "quantity": 1}}  # fmt: skip
            return page([{"id": "8", "attributes": sub}])
        if path == "/prices/5":
            price = {"unit_price": 1000, "renewal_interval_unit": "month", "renewal_interval_quantity": 1}
            return _json({"data": {"attributes": price}})
        assert path == "/stores/1", path
        return _json({"data": {"attributes": {"currency": "USD"}}})

    r = _fetch(LemonSqueezyAdapter(), {"api_key": "k"}, handler)
    got = {x.transaction_ref: (x.kind, x.amount_minor, x.fee_minor) for x in r.revenue}
    assert got == {
        "lemon:order:1": ("purchase", 1000, 100),
        "lemon:order:2": ("subscription", 1000, 100),
        "lemon:order:4:refund": ("refund", 500, 0),  # sold before the window, refunded inside it
        "lemon:invoice:21": ("subscription", 1000, 100),  # the initial invoice is order 2
    }
    assert {s.mrr_minor for s in r.subscriptions} == {1000}


# ------------------------------------------------------------- manual and CSV
def test_numbers_and_dates():
    cases = {"1,234.50": 1234.5, "1.234,50": 1234.5, "$12": 12, "12,5": 12.5, "1,234": 1234, "": None, "x": None}
    for raw, want in cases.items():
        assert parse_number(raw) == want, raw
    assert parse_day("2026-03-04T00:00:00") == parse_day("04.03.2026") == date(2026, 3, 4)
    assert parse_day("03/04/2026") is None  # March or April? Better refused than guessed.


def test_manual_spend_and_csv(client):
    app_id = client.get("/api/applications").json()[0]["id"]
    body = {
        "channel": "TikTok", "campaign": "Launch", "application_id": app_id, "start": D1.isoformat(),
        "end": TODAY.isoformat(), "amount_minor": 1000, "currency": "USD",
    }  # fmt: skip
    for _ in range(2):  # entering the same days again corrects them
        r = client.post("/api/ad-spend/manual", json=body)
        assert r.status_code == 201, r.text
    cid = r.json()["id"]
    with SessionLocal() as db:
        days = db.scalars(select(AdSpend.spend_minor).where(AdSpend.campaign_id == cid)).all()
        assert sorted(days) == [333, 333, 334]
    future = {**body, "end": (TODAY + timedelta(days=1)).isoformat()}
    assert client.post("/api/ad-spend/manual", json=future).status_code == 422
    assert client.post("/api/ad-spend/manual", json={**body, "application_id": 10**8}).status_code == 404

    csv = (
        "\ufeffDate;Campaign name;Amount spent (USD);Clicks\n"
        f"{D1};Reddit A;12,50;4\n{D1};Reddit A;2,50;1\nnot a date;x;1;1\n{D2};Reddit B;3;0\n"
    )
    payload = {"csv": csv, "channel": "Reddit", "application_id": None, "currency": "USD"}
    for _ in range(2):
        r = client.post("/api/ad-spend/import", json=payload)
        assert r.status_code == 200, r.text
        out = r.json()
        assert (out["rows"], out["campaigns"], out["skipped"]) == (3, 2, 1) and "Line 4" in out["errors"][0]
    page = client.get("/api/analytics/ad-spend", params={"preset": "7d"}).json()
    channels_ = {b["key"]: b["value"] for b in page["breakdowns"]["channels"]}
    assert channels_["TikTok"] == 1000 and channels_["Reddit"] == 1800
    apps = {b["key"]: b for b in page["breakdowns"]["applications"]}
    assert apps["0"]["value"] == 1800
    assert client.post("/api/ad-spend/import", json={**payload, "csv": "a,b\n1,2"}).status_code == 422
    assert client.delete(f"/api/ad-spend/campaigns/{cid}").status_code == 204


def test_dashboard_shows_what_is_left_after_ads(client):
    d = client.get("/api/analytics/dashboard").json()
    kpi = {k["key"]: k["value"] for k in d["kpis"]}
    assert kpi["ad_spend"] > 0 and d["breakdowns"]["waterfall"][-1]["value"] == kpi["after_ad_spend"]


def test_growth_is_isolated_and_pro(client, make_user):
    other = make_user("Other")
    with SessionLocal() as db:
        ws = _ws(other)
        cid = db.scalar(select(AdCampaign.id).where(AdCampaign.workspace_id == ws))
        rid = db.scalar(select(StoreReview.id).where(StoreReview.workspace_id == ws))
    assert cid and rid
    assert client.patch(f"/api/ad-spend/campaigns/{cid}", json={"application_id": None}).status_code == 404
    assert client.delete(f"/api/ad-spend/campaigns/{cid}").status_code == 404
    assert client.post(f"/api/reviews/{rid}/reply", json={"text": "hi"}).status_code == 404
    with SessionLocal() as db:
        db.get(Workspace, _ws(client)).plan = "free"
        db.commit()
    for path in ("/api/reviews", "/api/channels", "/api/analytics/ad-spend"):
        assert client.get(path).status_code == 402, path
    assert client.post("/api/ad-spend/import", json={"csv": "x"}).status_code == 402
    d = client.get("/api/analytics/dashboard").json()
    assert "ad_spend" not in {k["key"] for k in d["kpis"]}


# --------------------------------------------------------------------- reviews
def test_app_store_reviews_and_reply(client, http):  # noqa: F811
    sent = []

    def handler(req):
        path = req.url.path
        if path == "/v1/apps":
            attrs = {"name": "Acme", "sku": "acme", "bundleId": "com.acme"}
            return _json({"data": [{"id": "1", "attributes": attrs}]})
        if path == "/v1/apps/1/customerReviews":
            def review(rid, stars, days, reply=None):
                rel = {"response": {"data": {"id": reply, "type": "customerReviewResponses"}}} if reply else {}
                attrs = {"rating": stars, "title": "T", "body": "B", "reviewerNickname": "n",
                         "createdDate": _iso(TODAY - timedelta(days=days)), "territory": "USA"}  # fmt: skip
                return {"id": rid, "attributes": attrs, "relationships": rel}

            return _json({
                "data": [review("r1", 5, 1), review("r2", 2, 2, "a1"), review("old", 1, 900)],
                "included": [{"id": "a1", "type": "customerReviewResponses",
                              "attributes": {"responseBody": "Sorry!", "lastModifiedDate": _iso(D2)}}],
                "links": {"next": "https://api.appstoreconnect.apple.com/v1/must-not-be-read"},
            })  # fmt: skip
        if path == "/v1/customerReviewResponses":
            sent.append(json.loads(req.content)["data"])
            return _json({}, 201)
        assert "must-not-be-read" not in path
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    creds = {"issuer_id": "i", "key_id": "K", "private_key": _pem(), "vendor_number": "8"}
    r = client.post("/api/integrations/app_store_connect/connect", json={"credentials": creds})
    assert r.status_code == 200, r.text
    page = client.get("/api/reviews", params={"store": "app_store_connect"}).json()
    assert page["total"] == 2 and page["average"] == 3.5 and page["unanswered"] == 1
    assert [i["reply"] for i in page["items"]] == [None, "Sorry!"]
    rid = page["items"][0]["id"]
    r = client.post(f"/api/reviews/{rid}/reply", json={"text": "Thank you"})
    assert r.status_code == 200 and r.json()["reply"] == "Thank you"
    assert sent[0]["relationships"]["review"]["data"]["id"] == "r1"
    client.post("/api/integrations/app_store_connect/disconnect")


def test_demo_reviews_cannot_be_answered(client):
    page = client.get("/api/reviews", params={"unanswered": True}).json()
    assert page["total"] and all(i["reply"] is None for i in page["items"])
    assert client.post(f"/api/reviews/{page['items'][0]['id']}/reply", json={"text": "x"}).status_code == 409


# -------------------------------------------------------------------- channels
SLACK = "https://hooks.slack.com/services/T0/B0/abc"
BOT = "123456789:" + "A" * 35


@pytest.fixture()
def wire(monkeypatch):
    """Messages sent to Telegram, Slack and Discord."""
    state = {"sent": [], "updates": [], "status": 200}

    def handler(req):
        body = json.loads(req.content)
        if req.url.path.endswith("/getMe"):
            return _json({"ok": True, "result": {"username": "acme_bot"}})
        if req.url.path.endswith("/getUpdates"):
            return _json({"ok": True, "result": state["updates"]})
        state["sent"].append((req.url.host, body))
        if req.url.host == "api.telegram.org":
            return _json({"ok": True, "result": {}})
        return httpx.Response(state["status"], text="ok")

    monkeypatch.setattr(channels, "make_http_client", lambda: mock_client(handler))
    return state


def test_webhook_addresses_cannot_reach_other_hosts(client, wire):
    for url in (
        "http://hooks.slack.com/services/T0/B0/abc",
        "https://hooks.slack.com.evil.example/services/T0/B0/abc",
        "https://hooks.slack.com@169.254.169.254/services/x",
        "https://169.254.169.254/latest/meta-data",
        SLACK + "\n@evil.example",
    ):
        assert client.post("/api/channels", json={"kind": "slack", "secret": url}).status_code == 422, url
    assert client.post("/api/channels", json={"kind": "discord", "secret": SLACK}).status_code == 422
    assert not wire["sent"]


def test_slack_channel_reports_once_a_day(client, wire):
    r = client.post("/api/channels", json={"kind": "slack", "secret": SLACK})
    assert r.status_code == 201 and SLACK not in r.text and len(wire["sent"]) == 1
    cid = r.json()["id"]
    assert client.post(f"/api/channels/{cid}/test").status_code == 200
    assert "DevPulse" in wire["sent"][1][1]["text"]
    ws_id = _ws(client)
    with SessionLocal() as db:
        ws = db.get(Workspace, ws_id)
        morning = datetime.combine(TODAY, datetime.min.time()).replace(hour=9)
        assert channels.send_due_reports(db, ws, morning) == 0  # demo data is not reported daily
        i = db.scalar(select(Integration).where(Integration.workspace_id == ws_id, Integration.provider == "stripe"))
        i.status = "connected"
        db.commit()
        assert channels.send_due_reports(db, ws, morning.replace(hour=8)) == 0
        assert channels.send_due_reports(db, ws, morning) == 1
        assert channels.send_due_reports(db, ws, morning) == 0
        wire["status"] = 404
        assert channels.send_alert(db, ws_id, "Sync failed", "x") == 0
        assert "404" in db.get(MessageChannel, cid).last_error
        ws.plan = "free"
        assert channels.send_due_reports(db, ws, morning + timedelta(days=1)) == 0
        db.rollback()
        i.status = "demo"
        db.commit()
    assert client.delete(f"/api/channels/{cid}").status_code == 204


def test_telegram_needs_the_code(client, wire, monkeypatch):
    assert client.post("/api/channels", json={"kind": "telegram"}).status_code == 422  # no server bot
    r = client.post("/api/channels", json={"kind": "telegram", "secret": BOT}).json()
    assert BOT not in json.dumps(r) and r["pending"]
    assert r["connect_url"] == f"https://t.me/acme_bot?start={r['code']}"
    wire["updates"] = [{"message": {"text": "/start wrong", "chat": {"id": 5}}}]
    assert client.post(f"/api/channels/{r['id']}/confirm").json()["pending"] is True
    wire["updates"].append({"message": {"text": f"/start {r['code']}", "chat": {"id": 42, "first_name": "Al"}}})
    out = client.post(f"/api/channels/{r['id']}/confirm").json()
    assert out["pending"] is False and out["label"] == "Al" and out["code"] is None
    assert wire["sent"][-1][1]["chat_id"] == "42"
    client.delete(f"/api/channels/{r['id']}")


def test_google_ads_sign_in_needs_a_developer_token(client, monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "google_oauth_client_id", "id")
    monkeypatch.setattr(cfg, "google_oauth_client_secret", "s")
    start = "/api/integrations/google_ads/oauth/start"
    params = {"origin": cfg.cors_origin_list[0]}
    assert client.get(start, params=params).status_code == 404
    monkeypatch.setattr(cfg, "google_ads_developer_token", "dev")
    url = client.get(start, params=params).json()["url"]
    assert "adwords" in url and "google_ads%2Foauth%2Fcallback" in url
    assert client.get("/api/integrations/stripe/oauth/start", params=params).status_code == 404
    # A state made for one provider cannot be finished as another.
    state = httpx.URL(url).params["state"]
    r = client.get("/api/integrations/admob/oauth/callback", params={"code": "x", "state": state})
    assert r.status_code == 400


def test_providers_without_demo_data(client):
    rows = {i["provider"]: i for i in client.get("/api/integrations").json()}
    assert rows["paddle"]["status"] == "not_connected" and rows["paddle"]["demo_supported"] is False
    assert rows["meta_ads"]["status"] == "demo"
    assert client.post("/api/integrations/paddle/enable-demo").status_code in (404, 409)
