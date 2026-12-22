"""Live integration paths, exercised against mocked provider APIs (httpx.MockTransport).

No real provider account is contacted: these tests check request shapes, parsing, encryption,
de-duplication, error handling and FX conversion.
"""

import csv
import gzip
import io
import json
import zipfile
from datetime import date, timedelta

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from sqlalchemy import delete, select

from app.currency import Converter, parse_ecb_xml, store_rates
from app.db import SessionLocal
from app.integrations.admob import parse_report
from app.integrations.app_store import AppStoreConnectAdapter
from app.integrations.google_play import GooglePlayConsoleAdapter
from app.models import (
    AppLink,
    FxRate,
    Integration,
    IntegrationCredential,
    RevenueRecord,
    SubscriptionSnapshot,
)
from app.security import decrypt_credentials, encrypt_credentials

TODAY = date.today()
RK = "rk_test_" + "a" * 24


def _ws(client) -> int:
    """The signed-in test user's workspace; the database also holds other users' workspaces."""
    return client.get("/api/auth/me").json()["workspaces"][0]["id"]


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture()
def http(monkeypatch):
    """Route provider calls to a handler set by the test: http.handler = fn(request) -> Response."""

    class Box:
        handler = staticmethod(lambda r: httpx.Response(500))
        calls: list[httpx.Request] = []

    def factory():
        def h(req):
            Box.calls.append(req)
            return Box.handler(req)

        return mock_client(h)

    monkeypatch.setattr("app.services.sync.make_http_client", factory)
    return Box


def _ts(d: date) -> int:
    from datetime import UTC, datetime, time

    return int(datetime.combine(d, time(12), tzinfo=UTC).timestamp())


def stripe_handler(req: httpx.Request) -> httpx.Response:
    if req.headers.get("authorization") != f"Bearer {RK}":
        return httpx.Response(401, json={"error": {"message": "Invalid API Key provided"}})
    if req.url.path == "/v1/balance_transactions":
        day = TODAY - timedelta(days=2)
        data = [
            {"id": "txn_1", "type": "charge", "amount": 999, "fee": 59, "currency": "usd", "created": _ts(day),
             "source": {"id": "ch_1", "invoice": "in_1", "metadata": {}}},
            {"id": "txn_2", "type": "charge", "amount": 1500, "fee": 74, "currency": "eur", "created": _ts(day),
             "source": {"id": "ch_2", "invoice": None, "metadata": {"devpulse_app": "Notes Pro"}}},
            {"id": "txn_3", "type": "refund", "amount": -999, "fee": 0, "currency": "usd", "created": _ts(TODAY),
             "source": {"id": "re_1", "metadata": {}}},
            {"id": "txn_4", "type": "payout", "amount": -5000, "fee": 0, "currency": "usd", "created": _ts(TODAY),
             "source": "po_1"},
        ]  # fmt: skip
        return httpx.Response(200, json={"data": data, "has_more": False})
    if req.url.path == "/v1/subscriptions":
        subs = [
            {"id": "sub_1", "status": "active", "currency": "usd", "start_date": _ts(TODAY - timedelta(days=40)),
             "ended_at": None, "items": {"data": [{"quantity": 1, "price": {"unit_amount": 999,
             "recurring": {"interval": "month", "interval_count": 1}}}]}},
            {"id": "sub_2", "status": "canceled", "currency": "usd", "start_date": _ts(TODAY - timedelta(days=20)),
             "ended_at": _ts(TODAY - timedelta(days=1)), "items": {"data": [{"quantity": 1, "price": {
             "unit_amount": 12000, "recurring": {"interval": "year", "interval_count": 1}}}]}},
        ]  # fmt: skip
        return httpx.Response(200, json={"data": subs, "has_more": False})
    return httpx.Response(404, json={"error": {"message": "not found"}})


def test_encryption_roundtrip():
    token = encrypt_credentials({"restricted_key": RK})
    assert RK not in token
    assert decrypt_credentials(token) == {"restricted_key": RK}


def test_stripe_connect_sync_and_secrets_never_returned(client, http):
    http.handler = staticmethod(stripe_handler)
    bad = client.post(
        "/api/integrations/stripe/connect", json={"credentials": {"restricted_key": "rk_test_wrong"}}
    )
    assert bad.status_code == 422 and "rejected" in bad.json()["detail"]

    r = client.post("/api/integrations/stripe/connect", json={"credentials": {"restricted_key": RK}})
    assert r.status_code == 200, r.text
    assert RK not in r.text
    body = client.get("/api/integrations").text
    assert RK not in body
    stripe = next(i for i in client.get("/api/integrations").json() if i["provider"] == "stripe")
    assert stripe["status"] == "connected" and stripe["has_credentials"]
    assert stripe["last_sync"]["status"] == "succeeded" and stripe["last_sync"]["is_demo"] is False
    assert {link["external_name"] for link in stripe["app_links"]} >= {"Stripe", "Notes Pro"}

    ws_id = _ws(client)
    with SessionLocal() as db:
        integ = db.scalar(
            select(Integration).where(Integration.provider == "stripe", Integration.workspace_id == ws_id)
        )
        cred = db.scalar(
            select(IntegrationCredential).where(IntegrationCredential.integration_id == integ.id)
        )
        assert RK not in cred.ciphertext and cred.public == {}
        recs = db.scalars(
            select(RevenueRecord).where(
                RevenueRecord.provider == "stripe", RevenueRecord.workspace_id == ws_id
            )
        ).all()
        assert all(not r.is_demo for r in recs)  # demo Stripe records were replaced
        by_ref = {r.transaction_ref: r for r in recs}
        assert by_ref["stripe:ch_1"].kind == "subscription" and by_ref["stripe:ch_1"].fee_minor == 59
        assert by_ref["stripe:ch_2"].kind == "purchase" and by_ref["stripe:ch_2"].currency == "EUR"
        assert by_ref["stripe:re_1"].kind == "refund" and by_ref["stripe:re_1"].amount_minor == 999
        assert not any(ref.startswith("stripe:po_") for ref in by_ref)
        snap = db.scalars(
            select(SubscriptionSnapshot).where(
                SubscriptionSnapshot.provider == "stripe",
                SubscriptionSnapshot.workspace_id == ws_id,
                SubscriptionSnapshot.day == TODAY - timedelta(days=5),
            )
        ).one()
        assert snap.active == 2 and snap.mrr_minor == 999 + 1000

    # Re-sync: same transactions are de-duplicated.
    again = client.post("/api/integrations/stripe/sync").json()
    assert again["last_sync"]["duplicates_skipped"] >= 3

    # Disconnect deletes the credentials.
    client.post("/api/integrations/stripe/disconnect")
    with SessionLocal() as db:
        assert (
            db.scalar(select(IntegrationCredential).where(IntegrationCredential.integration_id == integ.id))
            is None
        )


def test_sync_failure_marks_error_and_keeps_data(client, http):
    http.handler = staticmethod(stripe_handler)
    client.post("/api/integrations/stripe/connect", json={"credentials": {"restricted_key": RK}})
    http.handler = staticmethod(lambda r: httpx.Response(500, json={"error": {"message": "boom"}}))
    out = client.post("/api/integrations/stripe/sync").json()
    assert out["status"] == "error" and "HTTP 500" in out["last_error"]
    assert any(n["template"] == "sync_failed" for n in client.get("/api/notifications").json())
    dash = client.get("/api/analytics/revenue?preset=7d").json()
    assert "stripe" in dash["status"]["active_providers"]  # earlier data still counts
    with pytest.raises(AssertionError):
        assert client.post("/api/integrations/stripe/demo").status_code == 200  # live: demo refused (409)
    client.post("/api/integrations/stripe/disconnect")


def test_demo_reset_keeps_live_integrations(client, http):
    http.handler = staticmethod(stripe_handler)
    client.post("/api/integrations/stripe/connect", json={"credentials": {"restricted_key": RK}})
    client.post("/api/demo/reset")
    stripe = next(i for i in client.get("/api/integrations").json() if i["provider"] == "stripe")
    assert stripe["status"] == "connected" and stripe["has_credentials"]
    names = {a["name"] for a in client.get("/api/applications").json()}
    assert "Notes Pro" in names
    client.post("/api/integrations/stripe/disconnect")


def test_revenuecat_snapshot_and_precedence(client, http):
    def handler(req):
        if req.url.path.endswith("/metrics/overview"):
            return httpx.Response(200, json={"metrics": [
                {"id": "active_subscriptions", "value": 321}, {"id": "mrr", "value": 1234.5}]})  # fmt: skip
        if req.url.path == "/v2/projects":
            return httpx.Response(200, json={"items": [{"id": "proj1", "name": "Habit Flow"}]})
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    creds = {"secret_api_key": "sk_rc_secret", "project_id": "proj1"}
    r = client.post("/api/integrations/revenuecat/connect", json={"credentials": creds})
    assert r.status_code == 200, r.text
    rc = r.json()
    assert rc["public_credentials"] == {"project_id": "proj1"} and "sk_rc_secret" not in r.text
    with SessionLocal() as db:
        snap = db.scalars(
            select(SubscriptionSnapshot).where(
                SubscriptionSnapshot.provider == "revenuecat",
                SubscriptionSnapshot.workspace_id == _ws(client),
            )
        ).one()
        assert snap.active == 321 and snap.mrr_minor == 123450
    client.post("/api/integrations/revenuecat/disconnect")


def test_subscription_precedence_prefers_revenuecat():
    from app.repositories.metrics import subscription_rows

    with SessionLocal() as db:
        from app.models import Application, Workspace

        ws = db.scalar(select(Workspace))
        app = Application(workspace_id=ws.id, name="Prec", platforms=["ios"], category="x")
        db.add(app)
        db.flush()
        d = TODAY - timedelta(days=1)
        for prov, active in (("app_store_connect", 10), ("google_play_console", 5), ("revenuecat", 14)):
            db.add(SubscriptionSnapshot(workspace_id=ws.id, application_id=app.id, provider=prov, day=d, active=active,
                                        new=0, cancellations=0, mrr_minor=active * 100, currency="USD"))  # fmt: skip
        db.flush()
        from app.repositories.metrics import Scope

        scope = Scope(
            workspace_id=ws.id,
            providers=frozenset({"app_store_connect", "google_play_console", "revenuecat"}),
            app_id=app.id,
        )
        rows = subscription_rows(db, scope, d, d)
        assert [(r[2], r[3]) for r in rows] == [("revenuecat", 14)]
        scope2 = Scope(
            workspace_id=ws.id,
            providers=frozenset({"app_store_connect", "google_play_console"}),
            app_id=app.id,
        )
        assert sum(r[3] for r in subscription_rows(db, scope2, d, d)) == 15
        db.rollback()


# ------------------------------------------------------------------ App Store
def _p8() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


SALES_COLS = ["Provider", "Provider Country", "SKU", "Developer", "Title", "Version", "Product Type Identifier", "Units",
              "Developer Proceeds", "Begin Date", "End Date", "Customer Currency", "Country Code", "Currency of Proceeds",
              "Apple Identifier", "Customer Price", "Promo Code", "Parent Identifier", "Subscription", "Period"]  # fmt: skip


def _tsv(cols, rows) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, delimiter="\t")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in cols})
    return gzip.compress(buf.getvalue().encode())


def test_app_store_sales_report_parsing():
    import jwt as pyjwt

    day = TODAY - timedelta(days=2)
    sales = _tsv(SALES_COLS, [
        {"SKU": "notes", "Title": "Notes Pro", "Product Type Identifier": "1F", "Units": "40", "Customer Price": "0",
         "Developer Proceeds": "0", "Customer Currency": "USD", "Currency of Proceeds": "USD"},
        {"SKU": "notes.monthly", "Title": "Monthly", "Product Type Identifier": "IAY", "Units": "3",
         "Customer Price": "4.99", "Developer Proceeds": "4.24", "Customer Currency": "USD",
         "Currency of Proceeds": "USD", "Parent Identifier": "notes"},
        {"SKU": "notes.lifetime", "Title": "Lifetime", "Product Type Identifier": "IA1", "Units": "-1",
         "Customer Price": "29.99", "Developer Proceeds": "20.99", "Customer Currency": "EUR",
         "Currency of Proceeds": "EUR", "Parent Identifier": "notes"},
    ])  # fmt: skip
    subs = _tsv(["App Name", "App Apple ID", "Standard Subscription Duration", "Customer Price", "Customer Currency",
                 "Developer Proceeds", "Proceeds Currency", "Active Standard Price Subscriptions"],
                [{"App Name": "Notes Pro", "App Apple ID": "123", "Standard Subscription Duration": "1 Year",
                  "Customer Price": "24", "Customer Currency": "USD", "Developer Proceeds": "20.4",
                  "Proceeds Currency": "USD", "Active Standard Price Subscriptions": "50"}])  # fmt: skip
    seen = []
    key = _p8()

    def handler(req):
        if req.url.path != "/v1/salesReports":
            return httpx.Response(403, json={"errors": [{"detail": "Finance key"}]})
        auth = req.headers["authorization"].split()[1]
        claims = pyjwt.decode(auth, options={"verify_signature": False})
        assert claims["aud"] == "appstoreconnect-v1" and claims["iss"] == "issuer"
        assert pyjwt.get_unverified_header(auth)["kid"] == "KEY1"
        p = req.url.params
        seen.append((p["filter[reportType]"], p["filter[reportDate]"]))
        if p["filter[reportDate]"] != day.isoformat():
            return httpx.Response(404, json={"errors": [{"detail": "no report"}]})
        return httpx.Response(200, content=sales if p["filter[reportType]"] == "SALES" else subs)

    adapter = AppStoreConnectAdapter()
    creds = adapter.clean_credentials(
        {"issuer_id": "issuer", "key_id": "KEY1", "private_key": key, "vendor_number": "8"}
    )
    res = adapter.fetch(creds, day - timedelta(days=1), day, mock_client(handler))
    assert ("SALES", day.isoformat()) in seen and ("SUBSCRIPTION", day.isoformat()) in seen
    assert res.apps["asc:notes"].name == "Notes Pro"
    sub = next(r for r in res.revenue if r.kind == "subscription")
    assert sub.application_ref == "asc:notes" and sub.amount_minor == 1497 and sub.fee_minor == 1497 - 1272
    ref = next(r for r in res.revenue if r.kind == "refund")
    assert ref.amount_minor == 2999 and ref.currency == "EUR" and ref.fee_minor == -(2999 - 2099)
    assert res.analytics[0].downloads == 40
    assert (
        res.subscriptions[0].active == 50 and res.subscriptions[0].mrr_minor == 8500
    )  # 50 × 20.40 / 12 = 85.00
    # A key without access to Analytics Reports still syncs sales, and says why the rest is missing.
    assert any("analytics" in n.lower() for n in res.notes)


def _csv_gz(cols, rows) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, delimiter="\t")
    w.writeheader()
    w.writerows(rows)
    return gzip.compress(buf.getvalue().encode())


def test_app_store_analytics_reports(monkeypatch):
    """Impressions and product page views (Discovery and Engagement), redownloads (Downloads)."""
    day = TODAY - timedelta(days=3)
    discovery = _csv_gz(
        ["Date", "App Apple Identifier", "Event", "Page Type", "Counts", "Unique Counts"],
        [
            {"Date": day.isoformat(), "Event": "Impression", "Page Type": "No page", "Counts": "900"},
            {"Date": day.isoformat(), "Event": "Impression", "Page Type": "Product page", "Counts": "100"},
            {"Date": day.isoformat(), "Event": "Page view", "Page Type": "Product page", "Counts": "40"},
            {"Date": day.isoformat(), "Event": "Page view", "Page Type": "Developer page", "Counts": "7"},
            {"Date": day.isoformat(), "Event": "Tap", "Page Type": "Product page", "Counts": "5"},
        ],
    )
    downloads = _csv_gz(
        ["Date", "App Apple Identifier", "Download Type", "Counts"],
        [
            {"Date": day.isoformat(), "Download Type": "First-time Download", "Counts": "4"},
            {"Date": day.isoformat(), "Download Type": "Redownload", "Counts": "3"},
            {"Date": day.isoformat(), "Download Type": "Auto-update", "Counts": "50"},
        ],
    )
    created = []

    def handler(req):
        path = req.url.path
        if path == "/v1/salesReports":
            return httpx.Response(404)
        if path == "/v1/apps":
            return httpx.Response(
                200, json={"data": [{"id": "679", "attributes": {"name": "Save", "sku": "save"}}]}
            )
        if path == "/v1/apps/679/analyticsReportRequests":
            return httpx.Response(
                200, json={"data": [{"id": "old", "attributes": {"stoppedDueToInactivity": True}}]}
            )
        if path == "/v1/analyticsReportRequests" and req.method == "POST":
            body = json.loads(req.content)
            assert body["data"]["attributes"]["accessType"] == "ONGOING"
            assert body["data"]["relationships"]["app"]["data"]["id"] == "679"
            created.append(body)
            return httpx.Response(201, json={"data": {"id": "req1"}})
        if path == "/v1/analyticsReportRequests/req1/reports":
            return httpx.Response(200, json={"data": [
                {"id": "r-det", "attributes": {"name": "App Store Discovery and Engagement Detailed"}},
                {"id": "r-std", "attributes": {"name": "App Store Discovery and Engagement Standard"}},
                {"id": "r-dl", "attributes": {"name": "App Downloads Standard"}},
            ]})  # fmt: skip
        if path in ("/v1/analyticsReports/r-std/instances", "/v1/analyticsReports/r-dl/instances"):
            assert req.url.params["filter[granularity]"] == "DAILY"
            rid = path.split("/")[3]
            return httpx.Response(200, json={"data": [
                {"id": f"{rid}-new", "attributes": {"processingDate": (day + timedelta(days=1)).isoformat()}},
                {"id": f"{rid}-old", "attributes": {"processingDate": (day - timedelta(days=60)).isoformat()}},
            ]})  # fmt: skip
        if path.startswith("/v1/analyticsReportInstances/") and path.endswith("/segments"):
            inst = path.split("/")[3]
            assert not inst.endswith("-old"), "instances before the sync window are not downloaded"
            return httpx.Response(
                200, json={"data": [{"attributes": {"url": f"https://files.example/{inst}.csv.gz"}}]}
            )
        if req.url.host == "files.example":
            assert "authorization" not in req.headers
            return httpx.Response(200, content=discovery if "r-std" in path else downloads)
        if path.endswith("/customerReviews"):
            return httpx.Response(403, json={"errors": [{"detail": "forbidden"}]})
        raise AssertionError(f"unexpected request {req.method} {req.url}")

    adapter = AppStoreConnectAdapter()
    creds = adapter.clean_credentials(
        {"issuer_id": "i", "key_id": "K", "private_key": _p8(), "vendor_number": "8"}
    )
    res = adapter.fetch(creds, day - timedelta(days=5), TODAY, mock_client(handler))
    assert len(created) == 1 and any("1-2 days" in n for n in res.notes)
    (row,) = [a for a in res.analytics if a.day == day]
    assert row.application_ref == "asc:save"
    assert (row.impressions, row.page_views, row.redownloads, row.downloads) == (1000, 40, 3, 0)
    assert res.apps["asc:save"].name == "Save"


def test_app_store_lists_every_app_even_without_sales_or_admin_key():
    """A new app with no sales yet still shows up, also when analytics are forbidden (403)."""

    def handler(req):
        path = req.url.path
        if path == "/v1/salesReports":
            return httpx.Response(404)
        if path == "/v1/apps":
            return httpx.Response(200, json={"data": [
                {"id": "1", "attributes": {"name": "Old App", "sku": "old", "bundleId": "com.x.old"}},
                {"id": "2", "attributes": {"name": "New App", "sku": "new", "bundleId": "com.x.new"}},
            ]})  # fmt: skip
        if path.endswith("/analyticsReportRequests"):
            return httpx.Response(403, json={"errors": [{"detail": "forbidden"}]})
        if path.endswith("/customerReviews"):
            return httpx.Response(403, json={"errors": [{"detail": "forbidden"}]})
        raise AssertionError(f"unexpected request {req.method} {req.url}")

    adapter = AppStoreConnectAdapter()
    creds = adapter.clean_credentials(
        {"issuer_id": "i", "key_id": "K", "private_key": _p8(), "vendor_number": "8"}
    )
    res = adapter.fetch(creds, TODAY - timedelta(days=2), TODAY, mock_client(handler))
    assert res.apps["asc:old"].name == "Old App"
    assert res.apps["asc:new"].name == "New App"
    assert res.apps["asc:new"].bundle_id == "com.x.new"


def test_app_store_rejects_bad_key():
    from app.integrations.base import InvalidCredentials

    with pytest.raises(InvalidCredentials):
        AppStoreConnectAdapter().clean_credentials(
            {"issuer_id": "i", "key_id": "k", "private_key": "nope", "vendor_number": "1"}
        )


def test_app_store_cleans_copied_labels_and_explains_issuer_mistakes():
    from app.integrations.base import InvalidCredentials

    base = {"issuer_id": "57246542-96fe-1a63-e053-0824d011072a", "key_id": "K", "private_key": _p8()}
    creds = AppStoreConnectAdapter().clean_credentials({**base, "vendor_number": "Vendor # 94675628"})
    assert creds["vendor_number"] == "94675628"
    with pytest.raises(InvalidCredentials, match="not an e-mail"):
        AppStoreConnectAdapter().clean_credentials(
            {**base, "issuer_id": "me@example.com", "vendor_number": "1"}
        )


def test_only_one_sync_per_integration_runs_at_a_time(client):
    from app.models import Integration
    from app.services import sync as live

    with SessionLocal() as db:
        i = db.scalar(select(Integration).where(Integration.workspace_id == _ws(client)))
        with live._exclusive(i.id):
            with pytest.raises(live.SyncInProgress):
                live.run_live_sync(db, i)
            assert all(r.integration_id != i.id for r in live.sync_all_due(db))
        assert i.id not in live._running


def test_app_link_created_by_a_concurrent_sync_is_reused(client, monkeypatch):
    from app.integrations.base import AppInfo
    from app.models import Application, Integration
    from app.services import sync as live

    ws_id = _ws(client)
    original = live._create_link

    def racing(db, integration, ref, info):
        # Another process links the same app between our lookup and our insert.
        with SessionLocal() as other:
            original(other, other.get(Integration, integration.id), ref, info)
            other.commit()
        return original(db, integration, ref, info)

    monkeypatch.setattr(live, "_create_link", racing)
    with SessionLocal() as db:
        i = db.scalar(select(Integration).where(Integration.workspace_id == ws_id))
        app_id = live._resolve_app(db, i, "race:app", AppInfo("Race"), {})
        db.commit()
        links = db.scalars(select(AppLink).where(AppLink.external_ref == "race:app")).all()
        assert len(links) == 1 and links[0].application_id == app_id
        db.delete(links[0])
        db.execute(delete(Application).where(Application.id == app_id))
        db.commit()


# ---------------------------------------------------------------- Google Play
def _sa_json() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return json.dumps({"type": "service_account", "client_email": "sa@p.iam.gserviceaccount.com", "private_key": pem,
                       "token_uri": "https://oauth2.googleapis.com/token"})  # fmt: skip


def _zip_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("report.csv", buf.getvalue())
    return out.getvalue()


def test_google_play_earnings_sales_and_installs():
    last_month = TODAY.replace(day=1) - timedelta(days=1)
    lm, cm = last_month.strftime("%Y%m"), TODAY.strftime("%Y%m")
    d1 = last_month.replace(day=10)
    earnings = _zip_csv([
        {"Description": "GPA.1", "Transaction Date": d1.strftime("%b %d, %Y"), "Transaction Type": "Charge",
         "Product Title": "Habit Flow", "Product id": "com.x.habit", "Product Type": "1", "Base Plan ID": "monthly",
         "Merchant Currency": "USD", "Amount (Merchant Currency)": "5.00"},
        {"Description": "GPA.1", "Transaction Date": d1.strftime("%b %d, %Y"), "Transaction Type": "Google fee",
         "Product Title": "Habit Flow", "Product id": "com.x.habit", "Product Type": "1", "Base Plan ID": "monthly",
         "Merchant Currency": "USD", "Amount (Merchant Currency)": "-0.75"},
        {"Description": "GPA.1", "Transaction Date": d1.strftime("%b %d, %Y"), "Transaction Type": "Tax",
         "Product Title": "Habit Flow", "Product id": "com.x.habit", "Product Type": "1", "Base Plan ID": "monthly",
         "Merchant Currency": "USD", "Amount (Merchant Currency)": "1.00"},
    ])  # fmt: skip
    sales = _zip_csv([
        {"Order Number": "GPA.2", "Order Charged Date": TODAY.isoformat(), "Financial Status": "Charged",
         "Product Title": "Habit Flow", "Product ID": "com.x.habit", "Product Type": "inapp",
         "Currency of Sale": "TRY", "Item Price": "100.00", "Base Plan ID": ""},
    ])  # fmt: skip
    installs = (f"Date,Package Name,Daily User Installs\n{TODAY.isoformat()},com.x.habit,12\n").encode(
        "utf-16"
    )

    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            assert b"jwt-bearer" in req.content
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        assert req.headers["authorization"] == "Bearer tok"
        path = req.url.path
        if path.endswith("/o"):
            prefix = req.url.params["prefix"]
            names = {f"earnings/earnings_{lm}": [f"earnings/earnings_{lm}_1.zip"], f"sales/salesreport_{cm}": [f"sales/salesreport_{cm}.zip"],
                     "stats/installs/installs_": [f"stats/installs/installs_com.x.habit_{cm}_overview.csv",
                                                  "stats/installs/installs_com.x.brand.new_202001_overview.csv"]}.get(prefix, [])  # fmt: skip
            return httpx.Response(200, json={"items": [{"name": n} for n in names]})
        if "earnings" in path:
            return httpx.Response(200, content=earnings)
        if "salesreport" in path:
            return httpx.Response(200, content=sales)
        if "installs" in path:
            return httpx.Response(200, content=installs)
        return httpx.Response(404)

    adapter = GooglePlayConsoleAdapter()
    creds = adapter.clean_credentials(
        {"service_account_json": _sa_json(), "bucket_id": "gs://pubsite_prod_123/"}
    )
    assert creds["bucket_id"] == "pubsite_prod_123"
    res = adapter.fetch(creds, last_month.replace(day=1), TODAY, mock_client(handler))
    final = next(r for r in res.revenue if r.transaction_ref == "GPA.1")
    assert final.kind == "subscription" and final.amount_minor == 500 and final.fee_minor == 75
    est = next(r for r in res.revenue if r.transaction_ref == "gpsales:GPA.2")
    assert est.currency == "TRY" and est.amount_minor == 10000 and est.fee_minor == 1500
    assert res.supersede and res.supersede[0][0] == "gpsales:"
    assert res.apps["gp:com.x.habit"].bundle_id == "com.x.habit"
    assert res.analytics[0].downloads == 12
    # A package with an installs file but no data in the window is still an application.
    assert res.apps["gp:com.x.brand.new"].bundle_id == "com.x.brand.new"


# ---------------------------------------------------------------------- AdMob
def test_admob_report_parsing():
    res = parse_report([
        {"header": {"localizationSettings": {"currencyCode": "USD"}}},
        {"row": {"dimensionValues": {"DATE": {"value": "20260301"}, "APP": {"value": "ca-app-pub-1~2", "displayLabel": "Quiz"}},
                 "metricValues": {"IMPRESSIONS": {"integerValue": "1000"}, "CLICKS": {"integerValue": "12"},
                                  "ESTIMATED_EARNINGS": {"microsValue": "2345678"}}}},
        {"footer": {"matchingRowCount": "1"}},
    ])  # fmt: skip
    ad = res.ads[0]
    assert (
        ad.day == date(2026, 3, 1) and ad.impressions == 1000 and ad.clicks == 12 and ad.earnings_minor == 235
    )
    assert res.apps["admob:ca-app-pub-1~2"].name == "Quiz"


def test_admob_connect_uses_refresh_token(client, http):
    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            assert b"grant_type=refresh_token" in req.content
            return httpx.Response(200, json={"access_token": "at"})
        if req.url.path == "/v1/accounts/pub-123":
            return httpx.Response(200, json={"name": "accounts/pub-123"})
        if req.url.path.endswith("networkReport:generate"):
            spec = json.loads(req.content)["reportSpec"]
            assert spec["dimensions"] == ["DATE", "APP"]
            return httpx.Response(200, json=[{"header": {}}, {"row": {"dimensionValues": {
                "DATE": {"value": TODAY.strftime("%Y%m%d")}, "APP": {"value": "app1", "displayLabel": "Quiz"}},
                "metricValues": {"IMPRESSIONS": {"integerValue": "10"}, "ESTIMATED_EARNINGS": {"microsValue": "50000"}}}}])  # fmt: skip
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    creds = {"publisher_id": "pub-123", "client_id": "cid", "client_secret": "cs", "refresh_token": "rt"}
    r = client.post("/api/integrations/admob/connect", json={"credentials": creds})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["public_credentials"] == {"publisher_id": "pub-123", "client_id": "cid"}
    assert out["last_sync"]["status"] == "succeeded"
    with SessionLocal() as db:
        assert db.scalar(select(AppLink).where(AppLink.external_ref == "admob:app1")).external_name == "Quiz"
    client.post("/api/integrations/admob/disconnect")


def test_diagnose_reports_requests_without_secrets(client, http):
    from app.diagnose import diagnose
    from app.models import Integration

    secret = "1//refresh-SECRET"
    http.handler = staticmethod(
        lambda req: (
            httpx.Response(200, json={"access_token": "ya29.tok"})
            if req.url.host == "oauth2.googleapis.com"
            else httpx.Response(200, json={"name": "accounts/pub-9"})
        )
    )
    creds = {
        "publisher_id": "pub-9",
        "client_id": "cid",
        "client_secret": "cs-SECRET",
        "refresh_token": secret,
    }
    assert client.post("/api/integrations/admob/connect", json={"credentials": creds}).status_code == 200

    http.handler = staticmethod(
        lambda req: (
            httpx.Response(200, json={"access_token": "ya29.tok"})
            if req.url.host == "oauth2.googleapis.com"
            else httpx.Response(
                403, json={"error": {"message": "PERMISSION_DENIED: AdMob API has not been used"}}
            )
        )
    )
    with SessionLocal() as db:
        integ = db.scalar(
            select(Integration).where(
                Integration.provider == "admob", Integration.workspace_id == _ws(client)
            )
        )
        out = diagnose(integ)
    assert "POST oauth2.googleapis.com/token -> 200" in out
    assert "GET admob.googleapis.com/v1/accounts/pub-9 -> 403" in out
    assert "PERMISSION_DENIED" in out and "FAILED during validate" in out
    assert "SECRET" not in out and "ya29" not in out
    client.post("/api/integrations/admob/disconnect")


# ------------------------------------------------------------------------- FX
ECB = b"""<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
<Cube><Cube time="%s"><Cube currency="USD" rate="1.25"/><Cube currency="JPY" rate="160"/><Cube currency="TRY" rate="40"/></Cube>
</Cube></gesmes:Envelope>"""


@pytest.fixture()
def fx_rates():
    with SessionLocal() as db:
        store_rates(db, parse_ecb_xml(ECB % (TODAY - timedelta(days=60)).isoformat().encode()))
    yield
    with SessionLocal() as db:
        db.execute(delete(FxRate))
        db.commit()


def test_converter_handles_minor_units(fx_rates):
    with SessionLocal() as db:
        c = Converter(db, "EUR")
        assert c.convert(1250, "USD", TODAY) == 1000  # $12.50 → €10.00 (falls back to the latest rate)
        assert Converter(db, "JPY").convert(125, "USD", TODAY) == 160  # $1.25 → ¥160 (0 decimals)
        assert Converter(db, "AZN").convert(100, "USD", TODAY) == 170  # pegged 1.70
        assert Converter(db, "EUR").convert(100, "XXX", TODAY) == 0


def test_workspace_currency_converts_reports(client, fx_rates):
    usd = client.get("/api/analytics/revenue?preset=30d").json()
    cur = {c["code"]: c["supported"] for c in client.get("/api/settings").json()["currencies"]}
    assert cur["EUR"] and cur["AZN"] and cur["TRY"] and not cur["GBP"]
    assert client.patch("/api/workspace", json={"currency": "GBP"}).status_code == 422
    assert client.patch("/api/workspace", json={"currency": "EUR"}).status_code == 200
    eur = client.get("/api/analytics/revenue?preset=30d").json()
    assert eur["currency"] == "EUR"
    gross = lambda resp: next(k["value"] for k in resp["kpis"] if k["key"] == "gross_revenue")  # noqa: E731
    assert gross(eur) == pytest.approx(gross(usd) / 1.25, rel=0.002)
    client.patch("/api/workspace", json={"currency": "USD"})


# ------------------------------------------------------------------ AI & mail
class FakeMessages:
    def __init__(self, payload, stop="end_turn"):
        self.payload, self.stop, self.kwargs = payload, stop, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        block = type("B", (), {"type": "text", "text": json.dumps(self.payload)})()
        return type("R", (), {"stop_reason": self.stop, "content": [block]})()


def test_ai_insights_and_fallback(client, monkeypatch):
    from app.config import get_settings
    from app.insights import anthropic_ai

    monkeypatch.setattr(get_settings(), "insights_provider", "anthropic")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")
    anthropic_ai._cache.clear()
    fake = FakeMessages({"insights": [{"severity": "positive", "category": "revenue", "title": "Gəlir artır",
                                       "body": "…", "metric_label": "Gəlir", "metric_value": "+5%"}]})  # fmt: skip
    client_obj = type("C", (), {"beta": type("B", (), {"messages": fake})()})()
    monkeypatch.setattr(anthropic_ai, "_client", lambda: client_obj)
    r = client.get("/api/analytics/insights?preset=30d&lang=az").json()
    assert r["ai"] is True and r["insights"][0]["title"] == "Gəlir artır"
    assert "Azerbaijani" in fake.kwargs["system"]
    sent = json.loads(fake.kwargs["messages"][0]["content"])
    assert "metrics" in sent and "transaction_ref" not in json.dumps(sent)
    # Cached: a second request does not call the model again.
    fake.kwargs = None
    client.get("/api/analytics/insights?preset=30d&lang=az")
    assert fake.kwargs is None
    # Refusal → rules engine.
    anthropic_ai._cache.clear()
    monkeypatch.setattr(
        anthropic_ai,
        "_client",
        lambda: type("C", (), {"beta": type("B", (), {"messages": FakeMessages({}, "refusal")})()})(),
    )
    r = client.get("/api/analytics/insights?preset=30d&lang=az").json()
    assert r["ai"] is False and r["generator"] == "rules" and r["fallback_reason"]


def test_email_test_endpoint(client, monkeypatch):
    assert client.post("/api/notifications/test-email").status_code == 409
    from app.config import get_settings

    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            sent.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            sent.append("tls")

        def login(self, u, p):
            sent.append(("login", u))

        def send_message(self, msg):
            sent.append(("msg", msg["To"], msg["Subject"], msg.get_content()))

    cfg = get_settings()
    for k, v in {
        "smtp_host": "smtp.test",
        "smtp_from": "bot@test",
        "smtp_user": "u",
        "smtp_password": "p",
    }.items():
        monkeypatch.setattr(cfg, k, v)
    monkeypatch.setattr("app.services.notify.smtplib.SMTP", FakeSMTP)
    client.patch("/api/me", json={"language": "tr"})
    r = client.post("/api/notifications/test-email")
    assert r.status_code == 200, r.text
    msg = next(s for s in sent if s[0] == "msg")
    assert msg[2] == "DevPulse test e-postası" and "tls" in sent
    client.patch("/api/me", json={"language": "en"})


def test_store_metrics_reach_the_application_view(client):
    from app.integrations.base import FetchResult, NormalizedAnalyticsDay
    from app.models import Integration
    from app.services.sync import write_result

    ws_id = _ws(client)
    day = TODAY - timedelta(days=2)
    result = FetchResult(
        analytics=[
            NormalizedAnalyticsDay("asc:funnel", day, downloads=4),
            NormalizedAnalyticsDay("asc:funnel", day, impressions=1000, page_views=40, redownloads=3),
        ]
    )
    with SessionLocal() as db:
        i = db.scalar(
            select(Integration).where(
                Integration.workspace_id == ws_id, Integration.provider == "app_store_connect"
            )
        )
        write_result(db, i, result)
        db.commit()
        app_id = db.scalar(select(AppLink.application_id).where(AppLink.external_ref == "asc:funnel"))
    r = client.get(f"/api/analytics/applications/{app_id}", params={"preset": "7d"})
    assert r.status_code == 200, r.text
    store = {k["key"]: k["value"] for k in r.json()["store_kpis"]}
    assert store == {"store_impressions": 1000, "page_views": 40, "page_conversion": 0.1, "redownloads": 3}
    downloads = next(k for k in r.json()["kpis"] if k["key"] == "downloads")
    assert downloads["value"] == 4
    client.delete(f"/api/applications/{app_id}")
    # Apps without listing data keep the old payload: no store KPIs.
    other = client.get("/api/applications").json()[0]["id"]
    assert client.get(f"/api/analytics/applications/{other}").json()["store_kpis"] == []


def test_live_apps_show_connected_with_revenue(client, http):
    """QA 17.12 NEW-01: synced apps must not read "not_connected" on the Applications page."""
    http.handler = staticmethod(stripe_handler)
    r = client.post("/api/integrations/stripe/connect", json={"credentials": {"restricted_key": RK}})
    assert r.status_code == 200, r.text
    stripe = next(i for i in client.get("/api/integrations").json() if i["provider"] == "stripe")
    linked = {link["application_id"] for link in stripe["app_links"]}
    apps = {a["id"]: a for a in client.get("/api/applications").json()}
    for app_id in linked:
        assert apps[app_id]["connection_status"] == "connected", apps[app_id]
    assert sum(apps[a]["revenue_30d_minor"] for a in linked) > 0
    # Links lost (e.g. in a database move): the stored live records still show the app as connected.
    with SessionLocal() as db:
        db.execute(delete(AppLink).where(AppLink.application_id.in_(linked)))
        db.commit()
    apps = {a["id"]: a for a in client.get("/api/applications").json()}
    with_revenue = [a for a in linked if apps[a]["revenue_30d_minor"] > 0]
    assert with_revenue and all(apps[a]["connection_status"] == "connected" for a in with_revenue)
    assert client.get(f"/api/applications/{with_revenue[0]}").json()["connection_status"] == "connected"
    client.post("/api/integrations/stripe/disconnect")
    apps = {a["id"]: a for a in client.get("/api/applications").json()}
    assert all(apps[a]["connection_status"] == "not_connected" for a in with_revenue)


def test_app_store_apple_id_from_sales_matches_subscriptions_and_admob():
    """QA 17.12 BUG-03: without the apps API, the sales report's Apple ID is the app's store id, and the
    subscription report (whose app name can differ) joins the same app instead of adding a 2nd link."""
    day = TODAY - timedelta(days=2)
    cols = SALES_COLS
    sales = _tsv(cols, [
        {"SKU": "savedo-ios-001", "Title": "Save & Do", "Product Type Identifier": "1F", "Units": "5",
         "Customer Price": "0", "Developer Proceeds": "0", "Customer Currency": "USD",
         "Currency of Proceeds": "USD", "Apple Identifier": "6799036939"},
        {"SKU": "savedo.monthly", "Title": "Monthly", "Product Type Identifier": "IAY", "Units": "1",
         "Customer Price": "2.99", "Developer Proceeds": "2.54", "Customer Currency": "USD",
         "Currency of Proceeds": "USD", "Parent Identifier": "savedo-ios-001", "Apple Identifier": "111"},
    ])  # fmt: skip
    subs = _tsv(["App Name", "App Apple ID", "Standard Subscription Duration", "Customer Price", "Customer Currency",
                 "Developer Proceeds", "Proceeds Currency", "Active Standard Price Subscriptions"],
                [{"App Name": "Save & Do: Daily Planner", "App Apple ID": "6799036939",
                  "Standard Subscription Duration": "1 Month", "Customer Price": "2.99", "Customer Currency": "USD",
                  "Developer Proceeds": "2.54", "Proceeds Currency": "USD",
                  "Active Standard Price Subscriptions": "2"}])  # fmt: skip

    def handler(req):
        if req.url.path != "/v1/salesReports":
            return httpx.Response(403, json={"errors": [{"detail": "Finance key"}]})
        p = req.url.params
        if p["filter[reportDate]"] != day.isoformat():
            return httpx.Response(404, json={"errors": [{"detail": "no report"}]})
        return httpx.Response(200, content=sales if p["filter[reportType]"] == "SALES" else subs)

    adapter = AppStoreConnectAdapter()
    creds = adapter.clean_credentials(
        {"issuer_id": "issuer", "key_id": "KEY1", "private_key": _p8(), "vendor_number": "8"}
    )
    res = adapter.fetch(creds, day - timedelta(days=1), day, mock_client(handler))
    assert set(res.apps) == {"asc:savedo-ios-001"}
    assert res.apps["asc:savedo-ios-001"].store_ids == ("6799036939",)
    assert res.subscriptions[0].application_ref == "asc:savedo-ios-001"


def test_app_store_new_subscriptions_and_cancellations_from_events():
    """New and cancelled App Store subscriptions come from the event report (QA 22.12: always 0 before)."""
    day = TODAY - timedelta(days=2)
    subs = _tsv(["App Name", "App Apple ID", "Standard Subscription Duration", "Developer Proceeds",
                 "Proceeds Currency", "Active Standard Price Subscriptions"],
                [{"App Name": "Notes Pro", "App Apple ID": "123", "Standard Subscription Duration": "1 Month",
                  "Developer Proceeds": "2.15", "Proceeds Currency": "USD", "Active Standard Price Subscriptions": "2"}])  # fmt: skip
    cols = ["Event Date", "Event", "App Name", "App Apple ID", "Introductory Price Type", "Quantity"]
    events = _tsv(cols, [
        {"Event": "Subscribe", "App Name": "Notes Pro", "App Apple ID": "123", "Quantity": "1"},
        {"Event": "Start Introductory Price", "App Name": "Notes Pro", "App Apple ID": "123",
         "Introductory Price Type": "Free Trial", "Quantity": "3"},  # a free trial is not a paid subscription yet
        {"Event": "Paid Subscription from Introductory Price", "App Name": "Notes Pro", "App Apple ID": "123",
         "Introductory Price Type": "Free Trial", "Quantity": "1"},
        {"Event": "Renewal from Billing Retry", "App Name": "Notes Pro", "App Apple ID": "123", "Quantity": "1"},
        {"Event": "Cancel", "App Name": "Notes Pro", "App Apple ID": "123", "Quantity": "1"},
    ])  # fmt: skip

    def handler(req):
        if req.url.path != "/v1/salesReports":
            return httpx.Response(403, json={"errors": [{"detail": "Finance key"}]})
        p = req.url.params
        if p["filter[reportDate]"] != day.isoformat() or p["filter[reportType]"] == "SALES":
            return httpx.Response(404, json={"errors": [{"detail": "no report"}]})
        return httpx.Response(
            200, content=events if p["filter[reportType]"] == "SUBSCRIPTION_EVENT" else subs
        )

    adapter = AppStoreConnectAdapter()
    creds = adapter.clean_credentials(
        {"issuer_id": "issuer", "key_id": "KEY1", "private_key": _p8(), "vendor_number": "8"}
    )
    res = adapter.fetch(creds, day, day, mock_client(handler))
    (row,) = [s for s in res.subscriptions if s.day == day]
    assert (row.active, row.new, row.cancellations, row.mrr_minor) == (2, 2, 1, 430)
