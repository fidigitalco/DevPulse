"""Google Play subscription charges (QA 17.12 BUG-01): classification and SDK-derived subscriptions."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.integrations.base import FetchResult
from app.integrations.google_play import GooglePlayConsoleAdapter, apply_sdk_renewals, derive_subscriptions
from app.models import (
    Application,
    AppLink,
    AppUser,
    DailyAnalytics,
    Integration,
    RevenueRecord,
    SubscriptionSnapshot,
)
from app.services import ingestion
from app.services import sync as live
from tests.test_audience import _ws_id, pro  # noqa: F401  (fixture)

TODAY = date.today()
START = TODAY - timedelta(days=60)


def _earn(order, day, ptype="", sku="pro", ttype="Charge", amount="2.99", **extra):
    return {"Description": order, "Transaction Date": day.strftime("%b %d, %Y"), "Transaction Type": ttype,
            "Product Title": "Save & Do", "Product id": "com.x.save", "Product Type": ptype, "Sku Id": sku,
            "Merchant Currency": "USD", "Amount (Merchant Currency)": amount, **extra}  # fmt: skip


def _sale(order, day, ptype="", sku="pro", **extra):
    return {"Order Number": order, "Order Charged Date": day.isoformat(), "Financial Status": "Charged",
            "Product Title": "Save & Do", "Product ID": "com.x.save", "Product Type": ptype, "SKU ID": sku,
            "Currency of Sale": "USD", "Item Price": "2.99", **extra}  # fmt: skip


def _parse(earnings=(), sales=()):
    adapter, result, charges = GooglePlayConsoleAdapter(), FetchResult(), []
    adapter._earnings(list(earnings), START, TODAY, result, charges, True)
    adapter._sales(list(sales), START, TODAY, result, charges, True)
    result.context.update(gp_charges=charges, gp_window=(START, TODAY))
    derive_subscriptions(charges, START, TODAY, result)
    return result


@pytest.mark.parametrize(
    "extra",
    [
        {"ptype": "Subscription"},
        {"ptype": " SUBSCRIPTION "},
        {"ptype": "Abonelik"},
        {"ptype": "auto_renewing"},
        {"Base plan ID": "p1m"},  # header spelled differently
        {"Offer ID": "intro"},
        {"sku": "pro_monthly"},
    ],
)
def test_subscription_charges_are_recognized(extra):
    day = TODAY - timedelta(days=10)
    ptype = extra.pop("ptype", "")
    sku = extra.pop("sku", "pro")
    res = _parse(
        earnings=[_earn("GPA.1", day, ptype, sku, **extra)], sales=[_sale("GPA.2", day, ptype, sku, **extra)]
    )
    assert {r.transaction_ref: r.kind for r in res.revenue} == {
        "GPA.1": "subscription",
        "gpsales:GPA.2": "subscription",
    }
    today = [s for s in res.subscriptions if s.day == TODAY]
    assert sum(s.active for s in today) == 2
    assert sum(a.new_customers for a in res.analytics) == 2


@pytest.mark.parametrize("ptype", ["inapp", "In-app", "Managed product", ""])
def test_one_time_products_stay_purchases(ptype):
    day = TODAY - timedelta(days=10)
    # A one-time product named like a period ("monthly_pack") is still one-time when the type says so.
    sku = "coins" if ptype == "" else "monthly_pack"
    res = _parse(earnings=[_earn("GPA.1", day, ptype, sku)], sales=[_sale("GPA.2", day, ptype, sku)])
    assert {r.kind for r in res.revenue} == {"purchase"}
    assert res.subscriptions == []


def test_sdk_premium_end_days_turn_charges_into_subscriptions():
    """The live server: two $2.99 charges, Android premium ending one month after each."""
    d1, d2, d3 = TODAY - timedelta(days=22), TODAY - timedelta(days=11), TODAY - timedelta(days=5)
    res = _parse(earnings=[_earn("GPA.1", d1)], sales=[_sale("GPA.2", d2), _sale("GPA.3", d3)])
    assert {r.kind for r in res.revenue} == {"purchase"}
    n = apply_sdk_renewals(res, {"gp:com.x.save": [d1 + timedelta(days=30), d2 + timedelta(days=31)]})
    assert n == 2
    kinds = {r.transaction_ref: r.kind for r in res.revenue}
    assert kinds == {"GPA.1": "subscription", "gpsales:GPA.2": "subscription", "gpsales:GPA.3": "purchase"}
    today = [s for s in res.subscriptions if s.day == TODAY]
    assert (
        sum(s.active for s in today) == 2 and sum(s.mrr_minor for s in today) == 299 + 254
    )  # net: sales report fee estimated at 15%
    assert sum(s.new for s in res.subscriptions) == 2
    assert sum(a.new_customers for a in res.analytics) == 2


@pytest.fixture()
def play(client):
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        i = db.scalar(
            select(Integration).where(
                Integration.workspace_id == ws_id, Integration.provider == "google_play_console"
            )
        )
        if i is None:
            i = Integration(workspace_id=ws_id, provider="google_play_console")
            db.add(i)
        i.status = "connected"
        app = Application(workspace_id=ws_id, name="Save & Do", platforms=["android"], category="Utilities")
        db.add(app)
        db.flush()
        db.add(AppLink(integration_id=i.id, external_ref="gp:com.x.save", external_name="Save & Do",
                       application_id=app.id))  # fmt: skip
        db.commit()
        ids = (ws_id, i.id, app.id)
    yield ids
    with SessionLocal() as db:
        for model in (RevenueRecord, SubscriptionSnapshot, DailyAnalytics, AppUser):
            db.execute(delete(model).where(model.application_id == ids[2]))
        db.execute(delete(AppLink).where(AppLink.integration_id == ids[1]))
        db.execute(delete(Application).where(Application.id == ids[2]))
        db.get(Integration, ids[1]).status = "not_connected"
        db.commit()


def test_sync_uses_sdk_users_and_keeps_subscriptions(play):
    ws_id, iid, app_id = play
    d1, d2 = TODAY - timedelta(days=22), TODAY - timedelta(days=11)
    with SessionLocal() as db:
        for n, (until, platform) in enumerate(
            [
                (d1 + timedelta(days=30), "android"),
                (d2 + timedelta(days=31), "android"),
                (d2 + timedelta(days=31), "ios"),
            ]
        ):
            db.add(AppUser(workspace_id=ws_id, application_id=app_id, external_id=f"gp{n}", platform=platform,
                           premium=True, premium_source="store", premium_until=datetime.combine(until, datetime.min.time()),
                           first_seen_at=datetime.now(), last_seen_at=datetime.now()))  # fmt: skip
        db.commit()

    def sync():
        with SessionLocal() as db:
            live.write_result(
                db,
                db.get(Integration, iid),
                _parse(earnings=[_earn("GPA.1", d1)], sales=[_sale("GPA.2", d2)]),
            )
            db.commit()
            kinds = dict(
                db.execute(
                    select(RevenueRecord.transaction_ref, RevenueRecord.kind).where(
                        RevenueRecord.application_id == app_id
                    )
                ).all()
            )
            active = db.scalar(
                select(SubscriptionSnapshot.active).where(
                    SubscriptionSnapshot.application_id == app_id, SubscriptionSnapshot.day == TODAY
                )
            )
            new_customers = sum(
                db.scalars(
                    select(DailyAnalytics.new_customers).where(DailyAnalytics.application_id == app_id)
                )
            )
        return kinds, active, new_customers  # fmt: skip

    assert sync() == ({"GPA.1": "subscription", "gpsales:GPA.2": "subscription"}, 2, 2)
    # The users' premium lapses: the stored charges stay subscriptions (never downgraded).
    with SessionLocal() as db:
        for u in db.scalars(select(AppUser).where(AppUser.application_id == app_id)):
            u.premium, u.premium_source = False, ""
        db.commit()
    kinds, _active, _new = sync()
    assert kinds == {"GPA.1": "subscription", "gpsales:GPA.2": "subscription"}


def test_ingestion_never_downgrades_a_subscription(play):
    ws_id, _iid, app_id = play
    rec = dict(application_id=app_id, store="google_play", kind="subscription", transaction_ref="GPA.77",
               occurred_on=TODAY, amount_minor=299, fee_minor=45, currency="USD")  # fmt: skip
    with SessionLocal() as db:
        ingestion.ingest_revenue(db, ws_id, "google_play_console", [rec], False)
        ingestion.ingest_revenue(
            db, ws_id, "google_play_console", [{**rec, "kind": "purchase", "amount_minor": 300}], False
        )
        db.commit()
        row = db.scalar(select(RevenueRecord).where(RevenueRecord.transaction_ref == "GPA.77"))
        assert (row.kind, row.amount_minor) == ("subscription", 300)


# ------------------------------------------------------------- BUG-10 Sources "Avg. sessions"
def test_sources_avg_sessions_counts_active_days(pro):  # noqa: F811
    """Users who returned on other days had more than one session, even with session_start sent once."""
    from app.models import AppUserDay
    from tests.test_audience import _new_app

    app_id, _key = _new_app(pro, "Sessions App")
    ws_id = _ws_id(pro)
    now = datetime.now()
    with SessionLocal() as db:
        # (sessions counter, active days, first seen days ago)
        for n, (sessions, days, first) in enumerate([(1, 3, 5), (0, 2, 4), (5, 1, 1), (1, 1, 0)]):
            u = AppUser(workspace_id=ws_id, application_id=app_id, external_id=f"s{n}", platform="android",
                        source="reels", sessions=sessions, first_seen_at=now - timedelta(days=first), last_seen_at=now)  # fmt: skip
            db.add(u)
            db.flush()
            for d in range(days):
                db.add(AppUserDay(workspace_id=ws_id, application_id=app_id, app_user_id=u.id,
                                  day=(now - timedelta(days=d)).date()))  # fmt: skip
        db.commit()
    rows = pro.get("/api/audience/sources", params={"app_id": app_id}).json()["rows"]
    reels = next(r for r in rows if r["source"] == "reels")
    assert reels["users"] == 4 and reels["returning"] == 3
    # 3 (days) + 2 (days) + 5 (counter) + 1 = 11 sessions over 4 users.
    assert reels["avg_sessions"] == 2.8
    pro.delete(f"/api/applications/{app_id}")


def test_mrr_is_net_of_googles_fee():
    day = TODAY - timedelta(days=10)
    res = _parse(
        earnings=[
            _earn("GPA.1", day, "Subscription"),
            _earn("GPA.1", day, "Subscription", ttype="Google fee", amount="-0.45"),
        ]
    )
    rev = next(r for r in res.revenue)
    assert rev.amount_minor == 299 and rev.fee_minor == 45
    assert next(s for s in res.subscriptions if s.day == TODAY).mrr_minor == 254


def test_new_order_id_continuing_a_subscription_is_not_new_or_a_lapse():
    """Google gave the same subscription a new order id when it renewed (QA 22.12): 1 new + 1 lapse before."""
    d1 = TODAY - timedelta(days=45)
    d2 = d1 + timedelta(days=31)  # the day after the first month ran out
    res = _parse(
        earnings=[
            _earn("GPA.1", d1, "Subscription", **{"Base Plan ID": "monthly"}),
            _earn("GPA.9", d2, "Subscription", **{"Base Plan ID": "monthly"}),
        ]
    )
    assert sum(s.new for s in res.subscriptions) == 1  # only the first order
    assert sum(s.cancellations for s in res.subscriptions) == 0
    assert all(s.active == 1 for s in res.subscriptions if d1 <= s.day <= TODAY)


def test_two_subscribers_of_the_same_product_stay_apart():
    d1, d2 = TODAY - timedelta(days=20), TODAY - timedelta(days=12)
    res = _parse(
        earnings=[
            _earn("GPA.1", d1, "Subscription", **{"Base Plan ID": "monthly"}),
            _earn("GPA.2", d2, "Subscription", **{"Base Plan ID": "monthly"}),
        ]
    )
    assert sum(s.new for s in res.subscriptions) == 2
    assert next(s for s in res.subscriptions if s.day == TODAY).active == 2


def test_product_title_is_not_the_app_name():
    """Play's Product Title names the product; only the app title in parentheses names the app (QA 22.12)."""
    day = TODAY - timedelta(days=5)
    row = _earn("GPA.7", day, "inapp", "all_packs")
    row.update({"Product Title": "All card packs (FlagFlip)", "Product id": "com.x.flagflip"})
    plain = _earn("GPA.8", day, "inapp", "coins")
    plain.update({"Product Title": "100 coins", "Product id": "com.x.coins"})
    res = _parse(earnings=[row, plain])
    assert res.apps["gp:com.x.flagflip"].name == "FlagFlip"
    assert res.apps["gp:com.x.coins"].name == "com.x.coins"  # not "100 coins"


def test_first_google_play_sync_loads_a_year():
    """Six-month views showed Google Play months before the 90-day first sync as $0 (QA 22.12)."""
    gp, other = Integration(provider="google_play_console"), Integration(provider="app_store_connect")
    gp.sync_runs, other.sync_runs = [], []
    assert live.sync_window(gp, TODAY)[0] == TODAY - timedelta(days=365)
    assert live.sync_window(other, TODAY)[0] == TODAY - timedelta(days=89)
