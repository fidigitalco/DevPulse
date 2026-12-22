"""Regression tests for the QA report of 16.12.2026 (BUG-01 … BUG-19)."""

import re
from datetime import date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.integrations.base import AppInfo, FetchResult, NormalizedAdDay
from app.integrations.google_play import GooglePlayConsoleAdapter, derive_subscriptions
from app.models import AdMetric, Application, AppLink, AppUser, Integration
from app.periods import PeriodError, bucket_start, resolve_period
from app.schemas import iso_timestamp
from app.services import sync as live
from app.services.analytics import SubsData, arpu
from tests.test_audience import _new_app, _ws_id, pro  # noqa: F401  (fixture)
from tests.test_live import _sa_json, _zip_csv, mock_client

TODAY = date.today()


# ------------------------------------------------------------- BUG-01 Google Play subscriptions
def test_google_play_subscriptions_without_base_plan_are_counted():
    """Subscription charges are subscriptions (not one-time purchases) and keep subscribers active."""
    first = TODAY - timedelta(days=20)
    renewal = TODAY - timedelta(days=5)
    month = TODAY.strftime("%Y%m")
    prev_month = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%Y%m")

    def row(order, day, ttype, amount, ptype="subscription", sku="premium_monthly"):
        return {"Description": order, "Transaction Date": day.strftime("%b %d, %Y"), "Transaction Type": ttype,
                "Product Title": "Save & Do", "Product id": "com.x.save", "Product Type": ptype, "Sku Id": sku,
                "Merchant Currency": "USD", "Amount (Merchant Currency)": amount}  # fmt: skip

    rows = [
        row("GPA.1", first, "Charge", "2.99"),
        row("GPA.1", first, "Google fee", "-0.45"),
        row("GPA.2", renewal, "Charge", "2.99"),
        row("GPA.3", renewal, "Charge", "1.99", ptype="inapp", sku="coins"),
    ]
    sales = _zip_csv(rows)
    by_month = {month: sales, prev_month: sales}

    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if req.url.path.endswith("/o"):
            prefix = req.url.params["prefix"]
            m = re.match(r"earnings/earnings_(\d{6})", prefix)
            names = [f"earnings/earnings_{m.group(1)}_1.zip"] if m and m.group(1) in by_month else []
            return httpx.Response(200, json={"items": [{"name": n} for n in names]})
        m = re.search(r"earnings_(\d{6})", req.url.path)
        return httpx.Response(200, content=by_month[m.group(1)]) if m else httpx.Response(404)

    adapter = GooglePlayConsoleAdapter()
    creds = adapter.clean_credentials({"service_account_json": _sa_json(), "bucket_id": "pubsite_prod_1"})
    res = adapter.fetch(creds, TODAY - timedelta(days=29), TODAY, mock_client(handler))
    kinds = {r.transaction_ref: r.kind for r in res.revenue}
    assert kinds == {"GPA.1": "subscription", "GPA.2": "subscription", "GPA.3": "purchase"}
    today = [s for s in res.subscriptions if s.day == TODAY]
    assert sum(s.active for s in today) == 2  # both monthly subscriptions are still running
    assert sum(s.mrr_minor for s in today) == 254 + 299  # net of Google's fee (GPA.2 has no fee row)
    assert sum(s.new for s in res.subscriptions) == 2
    assert sum(a.new_customers for a in res.analytics) == 2


def test_google_play_renewal_suffix_is_one_subscription():
    adapter = GooglePlayConsoleAdapter()
    result = FetchResult()
    charges = []
    start = TODAY - timedelta(days=60)
    rows = [
        {"Description": "GPA.9", "Transaction Date": start.strftime("%b %d, %Y"), "Transaction Type": "Charge",
         "Product id": "com.x", "Product Type": "1", "Amount (Merchant Currency)": "5", "Merchant Currency": "USD"},
        {"Description": "GPA.9..0", "Transaction Date": (start + timedelta(days=30)).strftime("%b %d, %Y"),
         "Transaction Type": "Charge", "Product id": "com.x", "Product Type": "1",
         "Amount (Merchant Currency)": "5", "Merchant Currency": "USD"},
    ]  # fmt: skip
    adapter._earnings(rows, start, TODAY, result, charges, True)
    assert all(r.kind == "subscription" for r in result.revenue)  # the renewal suffix marks it
    derive_subscriptions(charges, start, TODAY, result)
    assert sum(s.new for s in result.subscriptions) == 1
    assert max(s.active for s in result.subscriptions) == 1
    # The second charge covered 30 days; it lapsed afterwards.
    assert sum(s.cancellations for s in result.subscriptions) == 1


# ---------------------------------------------------------------------- BUG-02 timestamps
def test_timestamps_carry_their_utc_offset(client):
    assert re.search(r"[+-]\d\d:\d\d$", iso_timestamp(datetime(2026, 12, 16, 11, 35, 35)))
    for n in client.get("/api/notifications").json():
        assert re.search(r"([+-]\d\d:\d\d|Z)$", n["created_at"]), n["created_at"]


# --------------------------------------------------------------- BUG-03 / BUG-07 app matching
def test_same_app_names_match():
    assert live._same_name("CashSortPuzzle", "Cash Sort: Money Sort Puzzle")
    assert not live._same_name("Quiz", "Quiz Pro")  # one word is not enough
    assert not live._same_name("Habit Flow", "Save & Do")


@pytest.fixture()
def admob(client):
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        i = db.scalar(
            select(Integration).where(Integration.workspace_id == ws_id, Integration.provider == "admob")
        )
        if i is None:
            i = Integration(workspace_id=ws_id, provider="admob")
            db.add(i)
        i.status = "connected"
        db.commit()
        iid = i.id
    yield iid
    with SessionLocal() as db:
        db.execute(delete(AppLink).where(AppLink.integration_id == iid))
        db.get(Integration, iid).status = "not_connected"
        db.commit()


def _write(iid: int, ref: str, info: AppInfo) -> int:
    with SessionLocal() as db:
        i = db.get(Integration, iid)
        result = FetchResult(apps={ref: info}, ads=[NormalizedAdDay(ref, TODAY, 39, 5, 120, "USD")])
        live.write_result(db, i, result)
        db.commit()
        return db.scalar(
            select(AppLink.application_id).where(AppLink.integration_id == iid, AppLink.external_ref == ref)
        )


def test_admob_links_to_the_existing_app_by_name(client, admob):
    r = client.post(
        "/api/applications", json={"name": "CashSortPuzzle", "platforms": ["ios"], "category": "Games"}
    )
    app_id = r.json()["id"]
    linked = _write(admob, "admob:ca-app-pub-1~1", AppInfo("Cash Sort: Money Sort Puzzle", ("ios",)))
    assert linked == app_id
    client.delete(f"/api/applications/{app_id}")


def test_duplicate_created_by_a_sync_is_merged(client, admob):
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        dup = Application(workspace_id=ws_id, name="Cash Sort: Money Sort Puzzle", platforms=["web"],
                          category="Uncategorized", created_by="admob")  # fmt: skip
        db.add(dup)
        db.flush()
        db.add(AppLink(integration_id=admob, external_ref="admob:ca-app-pub-1~2", external_name=dup.name,
                       application_id=dup.id))  # fmt: skip
        db.commit()
        dup_id = dup.id
    r = client.post(
        "/api/applications", json={"name": "CashSortPuzzle", "platforms": ["ios"], "category": "Games"}
    )
    app_id = r.json()["id"]
    linked = _write(
        admob, "admob:ca-app-pub-1~2", AppInfo("Cash Sort: Money Sort Puzzle", ("ios",), None, ("123",))
    )
    assert linked == app_id
    with SessionLocal() as db:
        assert db.get(Application, dup_id) is None
        assert db.scalar(select(AdMetric.earnings_minor).where(AdMetric.application_id == app_id)) == 120
        assert "123" in (db.get(Application, app_id).store_ids or [])
    client.delete(f"/api/applications/{app_id}")


def test_duplicate_whose_link_and_creator_were_lost_is_merged(client, admob):
    """QA 17.12 BUG-03: the server's duplicate had no link and no created_by; the next sync folds it."""
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        dup = Application(workspace_id=ws_id, name="Cash Sort: Money Sort Puzzle", platforms=["web"],
                          category="Uncategorized")  # fmt: skip
        db.add(dup)
        db.flush()
        db.add(AdMetric(workspace_id=ws_id, application_id=dup.id, provider="admob", day=TODAY - timedelta(days=3),
                        impressions=10, clicks=1, earnings_minor=50, currency="USD", is_demo=False))  # fmt: skip
        db.commit()
        dup_id = dup.id
    r = client.post(
        "/api/applications", json={"name": "CashSortPuzzle", "platforms": ["ios"], "category": "Games"}
    )
    app_id = r.json()["id"]
    linked = _write(admob, "admob:ca-app-pub-1~3", AppInfo("Cash Sort: Money Sort Puzzle", ("ios",)))
    assert linked == app_id
    with SessionLocal() as db:
        assert db.get(Application, dup_id) is None
        earnings = db.scalars(select(AdMetric.earnings_minor).where(AdMetric.application_id == app_id)).all()
        assert sorted(earnings) == [50, 120]
    client.delete(f"/api/applications/{app_id}")


def test_user_apps_are_never_merged(client, admob):
    r = client.post(
        "/api/applications", json={"name": "Cash Sort", "platforms": ["ios"], "category": "Games"}
    )
    mine = r.json()["id"]
    r = client.post(
        "/api/applications", json={"name": "CashSortPuzzle", "platforms": ["ios"], "category": "Games"}
    )
    other = r.json()["id"]
    assert _write(admob, "admob:ca-app-pub-1~4", AppInfo("Cash Sort", ("ios",))) == mine
    with SessionLocal() as db:
        assert db.get(Application, mine) is not None
    client.delete(f"/api/applications/{mine}")
    client.delete(f"/api/applications/{other}")


# ------------------------------------------------------------------------- BUG-04 DAU
def test_daily_active_users_without_events(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "DAU App")
    for uid in ("a", "b", "c"):
        r = anon.post("/api/ingest/v1/identify", headers={"X-DevPulse-Key": key}, json={"user_id": uid})
        assert r.status_code == 202
    daily = pro.get("/api/audience/stats", params={"app_id": app_id}).json()["daily"]
    assert daily[-1]["active"] == 3
    with SessionLocal() as db:
        assert db.scalar(select(AppUser.id).where(AppUser.application_id == app_id)) is not None


# ------------------------------------------------------------- BUG-08 / BUG-18 periods
def test_custom_range_stops_at_today():
    today = date(2026, 12, 16)
    p = resolve_period("custom", date(2026, 12, 1), date(2027, 1, 31), today)
    assert p.end == today
    with pytest.raises(PeriodError):
        resolve_period("custom", date(2026, 12, 20), date(2026, 12, 31), today)


def test_weeks_can_start_on_sunday():
    d = date(2026, 12, 16)
    assert bucket_start(d, "week").weekday() == 0
    assert bucket_start(d, "week", 6).weekday() == 6
    assert bucket_start(d, "week", 6) <= d < bucket_start(d, "week", 6) + timedelta(days=7)


# ------------------------------------------------------------------------ BUG-09 ARPU
def test_arpu_is_mrr_per_subscriber():
    s = SubsData(daily_mrr={TODAY: 300, TODAY - timedelta(days=1): 300}, avg_active=2)
    assert arpu(s) == 150
    assert arpu(SubsData()) is None


# ------------------------------------------------------------- apps without the SDK
def test_applications_say_whether_the_sdk_sends_data(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "No SDK yet")

    def connected() -> bool:
        return next(a for a in pro.get("/api/applications").json() if a["id"] == app_id)["sdk_connected"]

    assert connected() is False
    anon.post("/api/ingest/v1/identify", headers={"X-DevPulse-Key": key}, json={"user_id": "first"})
    assert connected() is True
    assert pro.get(f"/api/applications/{app_id}").json()["sdk_connected"] is True
