"""Demo applications and (re)generation of a workspace's demo metrics."""

from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.demo.audience import seed_demo_audience
from app.demo.generator import generate_app
from app.demo.growth import refresh_demo_growth
from app.demo.profiles import DEMO_APPS
from app.models import (
    AdMetric,
    Application,
    DailyAnalytics,
    Integration,
    Notification,
    RevenueRecord,
    SubscriptionSnapshot,
    SyncRun,
    Workspace,
)
from app.services.ingestion import PROVIDER_PRECEDENCE, IngestStats, ingest_revenue, record_sync_run

DEFAULT_NOTIFICATION_PREFS = {
    "weekly_digest": True,
    "revenue_anomalies": True,
    "integration_errors": True,
    "product_updates": False,
}


def _create_demo_apps(db: Session, ws: Workspace) -> None:
    for spec in DEMO_APPS:
        db.add(
            Application(
                workspace_id=ws.id,
                name=spec["name"],
                icon=spec["icon"],
                color=spec["color"],
                platforms=spec["platforms"],
                category=spec["category"],
                bundle_id=spec["bundle_id"],
                is_demo=True,
                demo_profile=spec["profile"],
            )
        )
    db.flush()


def refresh_demo_metrics(db: Session, ws: Workspace, today: date | None = None) -> None:
    """Delete and regenerate all demo metric rows so the demo window ends today."""
    today = today or date.today()
    for model in (RevenueRecord, SubscriptionSnapshot, AdMetric, DailyAnalytics):
        db.execute(delete(model).where(model.workspace_id == ws.id, model.is_demo.is_(True)))
    integrations = {
        i.provider: i for i in db.scalars(select(Integration).where(Integration.workspace_id == ws.id))
    }
    db.execute(
        delete(SyncRun).where(
            SyncRun.integration_id.in_([i.id for i in integrations.values()]), SyncRun.is_demo.is_(True)
        )
    )

    apps = db.scalars(
        select(Application).where(Application.workspace_id == ws.id, Application.demo_profile.is_not(None))
    ).all()
    revenue_by_provider: dict[str, list[dict]] = {}
    subs, ads, daily = [], [], []
    for app in apps:
        data = generate_app(app.id, app.demo_profile, today)
        for provider, rows in data.revenue.items():
            revenue_by_provider.setdefault(provider, []).extend(rows)
        subs += data.subscriptions
        ads += data.ads
        daily += data.daily

    for rows, model in ((subs, SubscriptionSnapshot), (ads, AdMetric), (daily, DailyAnalytics)):
        if rows:
            db.execute(model.__table__.insert(), [{**r, "workspace_id": ws.id} for r in rows])

    started = datetime.now()
    snapshot_counts = {
        "admob": len(ads),
    }
    for provider in sorted(integrations, key=lambda p: PROVIDER_PRECEDENCE.get(p, 5)):
        stats = ingest_revenue(db, ws.id, provider, revenue_by_provider.get(provider, []), is_demo=True)
        extra = snapshot_counts.get(provider, 0)
        if extra:
            stats = IngestStats(stats.received + extra, stats.inserted + extra, stats.duplicates)
        integration = integrations[provider]
        if integration.status in ("demo", "connected") and stats.received:
            record_sync_run(db, integration, stats, started, is_demo=True)

    live = frozenset(p for p, i in integrations.items() if i.status in ("connected", "error"))
    refresh_demo_growth(db, ws, today, live)
    _seed_notifications(db, ws, integrations)
    seed_demo_audience(db, ws, datetime.combine(today, datetime.now().time()))
    ws.demo_refreshed_on = today
    db.commit()


def _seed_notifications(db: Session, ws: Workspace, integrations: dict[str, Integration]) -> None:
    exists = db.scalar(
        select(func.count()).select_from(Notification).where(Notification.workspace_id == ws.id)
    )
    if exists:
        return
    now = datetime.now()
    rc = integrations.get("revenuecat")
    dupes = rc.sync_runs[0].duplicates_skipped if rc and rc.sync_runs else 0
    db.add_all(
        [
            Notification(
                workspace_id=ws.id,
                kind="system",
                template="welcome",
                title="Welcome to DevPulse",
                body="This workspace is filled with demo data so you can explore every screen. "
                "Nothing here comes from a real account.",
                link="/settings",
                created_at=now - timedelta(hours=3),
            ),
            Notification(
                workspace_id=ws.id,
                kind="sync",
                template="demo_sync",
                params={"dupes": dupes},
                title="Demo sync completed",
                body=f"RevenueCat demo records overlapping App Store and Google Play were reconciled: "
                f"{dupes:,} duplicates skipped.",
                link="/integrations",
                created_at=now - timedelta(hours=2),
            ),
            Notification(
                workspace_id=ws.id,
                kind="insight",
                template="ads_down",
                title="Advertising revenue is down",
                body="AdMob estimated earnings fell compared with the previous period.",
                link="/insights",
                created_at=now - timedelta(minutes=40),
            ),
        ]
    )
