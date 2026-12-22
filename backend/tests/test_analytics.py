def _kpi(resp, key):
    return next(k for k in resp["kpis"] if k["key"] == key)


def test_revenue_identities_hold(client):
    r = client.get("/api/analytics/revenue?preset=30d").json()
    gross, net = _kpi(r, "gross_revenue")["value"], _kpi(r, "net_revenue")["value"]
    refunds, fees = _kpi(r, "refunds")["value"], _kpi(r, "commissions")["value"]
    assert gross > 0
    assert gross - refunds - fees == net
    assert sum(i["value"] for i in r["breakdowns"]["sources"]) == gross
    assert sum(i["value"] for i in r["breakdowns"]["applications"]) == gross
    assert sum(p["values"]["gross"] for p in r["series"]) == gross
    assert sum(p["values"]["net"] for p in r["series"]) == net


def test_dashboard_matches_revenue_page(client):
    d = client.get("/api/analytics/dashboard?preset=last_month").json()
    r = client.get("/api/analytics/revenue?preset=last_month").json()
    assert _kpi(d, "total_revenue")["value"] == _kpi(r, "gross_revenue")["value"]
    assert _kpi(d, "net_revenue")["value"] == _kpi(r, "net_revenue")["value"]


def test_granularity_does_not_change_totals(client):
    totals = set()
    for g in ("day", "week", "month"):
        r = client.get(
            f"/api/analytics/revenue?preset=custom&start=2026-01-01&end=2026-03-31&granularity={g}"
        )
        totals.add(sum(p["values"]["gross"] for p in r.json()["series"]))
    assert len(totals) == 1


def test_app_filter_is_subset(client):
    apps = client.get("/api/applications").json()
    total = _kpi(client.get("/api/analytics/revenue?preset=30d").json(), "gross_revenue")["value"]
    per_app = sum(
        _kpi(client.get(f"/api/analytics/revenue?preset=30d&app_id={a['id']}").json(), "gross_revenue")[
            "value"
        ]
        for a in apps
    )
    assert per_app == total


def test_subscription_metrics(client):
    s = client.get("/api/analytics/subscriptions?preset=30d").json()
    assert _kpi(s, "arr")["value"] == _kpi(s, "mrr")["value"] * 12
    churn = _kpi(s, "churn_rate")["value"]
    assert 0 < churn < 1


def test_ads_metrics(client):
    a = client.get("/api/analytics/advertising?preset=30d").json()
    imp, clk, earn = (_kpi(a, k)["value"] for k in ("impressions", "clicks", "earnings"))
    assert abs(_kpi(a, "ecpm")["value"] - earn / imp * 1000) < 1e-6
    assert abs(_kpi(a, "ctr")["value"] - clk / imp) < 1e-9


def test_disconnecting_integration_removes_its_data(client):
    before = _kpi(client.get("/api/analytics/advertising?preset=30d").json(), "earnings")["value"]
    assert before > 0
    client.post("/api/integrations/admob/disconnect")
    a = client.get("/api/analytics/advertising?preset=30d").json()
    assert _kpi(a, "earnings")["value"] == 0
    assert a["status"]["has_data"] is False
    client.post("/api/integrations/admob/demo")
    assert _kpi(client.get("/api/analytics/advertising?preset=30d").json(), "earnings")["value"] == before


def test_invalid_period_is_rejected(client):
    assert client.get("/api/analytics/dashboard?preset=custom").status_code == 422
    assert client.get("/api/analytics/dashboard?preset=bogus").status_code == 422
    assert (
        client.get("/api/analytics/dashboard?preset=custom&start=2026-02-01&end=2026-01-01").status_code
        == 422
    )


def test_insights_are_deterministic(client):
    a = client.get("/api/analytics/insights?preset=30d").json()
    b = client.get("/api/analytics/insights?preset=30d").json()
    assert a == b
    assert a["generator"] == "rules-v1"
    assert a["insights"]


def test_active_subscriptions_survive_store_reporting_delay(client):
    """Stores report snapshots days late: the latest one still counts for 'today'."""
    from datetime import date, timedelta

    from sqlalchemy import delete, select

    from app.db import SessionLocal
    from app.models import SubscriptionSnapshot

    apps = [a for a in client.get("/api/applications").json() if a["active_subscriptions"] > 0]
    assert apps
    app = apps[0]
    with SessionLocal() as db:
        db.execute(
            delete(SubscriptionSnapshot).where(
                SubscriptionSnapshot.application_id == app["id"],
                SubscriptionSnapshot.day > date.today() - timedelta(days=4),
            )
        )
        db.commit()
        assert db.scalar(select(SubscriptionSnapshot.id).where(SubscriptionSnapshot.application_id == app["id"]))
    after = next(a for a in client.get("/api/applications").json() if a["id"] == app["id"])
    assert after["active_subscriptions"] > 0
