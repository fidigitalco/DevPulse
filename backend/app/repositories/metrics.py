"""Read-side data access for metric tables.

Every query is scoped to a workspace, a date range, an optional application filter and
the set of *active* providers (integrations whose status is ``demo`` or ``connected``),
so disconnecting an integration removes its data from every report.

Money columns are converted to ``Scope.currency`` here, per row and per day, so the analytics
layer only ever sees amounts in one currency (see ``app.currency``).
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.currency import Converter
from app.models import AdMetric, Application, DailyAnalytics, Integration, RevenueRecord, SubscriptionSnapshot

# "error" = a live integration whose latest sync failed; its earlier data is still valid.
ACTIVE_STATUSES = ("demo", "connected", "error")


@dataclass(frozen=True)
class Scope:
    workspace_id: int
    providers: frozenset[str]
    app_id: int | None = None
    currency: str = "USD"
    # Active providers whose data is demo data (status "demo").
    demo_providers: frozenset[str] = frozenset()
    _fx: dict = field(default_factory=dict, compare=False, hash=False, repr=False)

    def converter(self, db: Session) -> Converter:
        if "c" not in self._fx:
            self._fx["c"] = Converter(db, self.currency)
        return self._fx["c"]

    @property
    def is_demo(self) -> bool:
        return bool(self.demo_providers)


def active_providers(db: Session, workspace_id: int) -> frozenset[str]:
    return frozenset(
        db.scalars(
            select(Integration.provider).where(
                Integration.workspace_id == workspace_id, Integration.status.in_(ACTIVE_STATUSES)
            )
        )
    )


def demo_providers(db: Session, workspace_id: int) -> frozenset[str]:
    return frozenset(
        db.scalars(
            select(Integration.provider).where(
                Integration.workspace_id == workspace_id, Integration.status == "demo"
            )
        )
    )


def make_scope(db: Session, workspace_id: int, currency: str, app_id: int | None = None) -> Scope:
    return Scope(
        workspace_id=workspace_id,
        providers=active_providers(db, workspace_id),
        app_id=app_id,
        currency=currency,
        demo_providers=demo_providers(db, workspace_id),
    )


def _apply(stmt, model, scope: Scope, day_col, start: date, end: date):
    stmt = stmt.where(
        model.workspace_id == scope.workspace_id,
        model.provider.in_(scope.providers),
        day_col >= start,
        day_col <= end,
    )
    if scope.app_id is not None:
        stmt = stmt.where(model.application_id == scope.app_id)
    return stmt


def revenue_rows(db: Session, scope: Scope, start: date, end: date) -> Sequence:
    """(day, application_id, store, kind, amount, fee) summed per group, in the scope currency."""
    m = RevenueRecord
    stmt = select(
        m.occurred_on,
        m.application_id,
        m.store,
        m.kind,
        m.currency,
        func.sum(m.amount_minor),
        func.sum(m.fee_minor),
    ).group_by(m.occurred_on, m.application_id, m.store, m.kind, m.currency)
    fx = scope.converter(db)
    out: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for day, app_id, store, kind, cur, amount, fee in db.execute(
        _apply(stmt, m, scope, m.occurred_on, start, end)
    ):
        agg = out[(day, app_id, store, kind)]
        agg[0] += fx.convert(int(amount or 0), cur, day)
        agg[1] += fx.convert(int(fee or 0), cur, day)
    return [(*k, a, f) for k, (a, f) in out.items()]


def ad_rows(db: Session, scope: Scope, start: date, end: date) -> Sequence:
    """(day, application_id, impressions, clicks, earnings), earnings in the scope currency."""
    m = AdMetric
    stmt = select(
        m.day,
        m.application_id,
        m.currency,
        func.sum(m.impressions),
        func.sum(m.clicks),
        func.sum(m.earnings_minor),
    ).group_by(m.day, m.application_id, m.currency)
    fx = scope.converter(db)
    out: dict[tuple, list[int]] = defaultdict(lambda: [0, 0, 0])
    for day, app_id, cur, imp, clk, earn in db.execute(_apply(stmt, m, scope, m.day, start, end)):
        agg = out[(day, app_id)]
        agg[0] += int(imp or 0)
        agg[1] += int(clk or 0)
        agg[2] += fx.convert(int(earn or 0), cur, day)
    return [(*k, *v) for k, v in out.items()]


def subscription_rows(db: Session, scope: Scope, start: date, end: date) -> Sequence:
    """Snapshot rows: (day, application_id, provider, active, new, cancellations, mrr).

    RevenueCat aggregates every store, so for an application that has RevenueCat snapshots the
    store-native snapshots are ignored; otherwise the same subscribers would be counted twice.
    """
    m = SubscriptionSnapshot
    stmt = select(
        m.day, m.application_id, m.provider, m.active, m.new, m.cancellations, m.mrr_minor, m.currency
    )
    rows = db.execute(_apply(stmt, m, scope, m.day, start, end).order_by(m.day)).all()
    rc_apps = {r[1] for r in rows if r[2] == "revenuecat"}
    fx = scope.converter(db)
    return [
        (d, app_id, prov, active, new, canc, fx.convert(int(mrr or 0), cur, d))
        for d, app_id, prov, active, new, canc, mrr, cur in rows
        if prov == "revenuecat" or app_id not in rc_apps
    ]


def daily_rows(db: Session, scope: Scope, start: date, end: date) -> Sequence:
    """(day, application_id, downloads, active_users, sessions, new_customers,
    impressions, page_views, redownloads)."""
    m = DailyAnalytics
    stmt = select(
        m.day,
        m.application_id,
        func.sum(m.downloads),
        func.sum(m.active_users),
        func.sum(m.sessions),
        func.sum(m.new_customers),
        func.sum(m.impressions),
        func.sum(m.page_views),
        func.sum(m.redownloads),
    ).group_by(m.day, m.application_id)
    return db.execute(_apply(stmt, m, scope, m.day, start, end)).all()


def first_data_day(db: Session, scope: Scope) -> date | None:
    """The first day any synced metric exists for the scope (workspace, active providers, app).

    Before it nothing was loaded (a first sync only reaches back so far), so reports show those
    buckets as "no data" instead of zeros."""
    if not scope.providers:
        return None
    days = []
    for model, col in (
        (RevenueRecord, RevenueRecord.occurred_on),
        (AdMetric, AdMetric.day),
        (SubscriptionSnapshot, SubscriptionSnapshot.day),
        (DailyAnalytics, DailyAnalytics.day),
    ):
        stmt = select(func.min(col)).where(
            model.workspace_id == scope.workspace_id, model.provider.in_(scope.providers)
        )
        if scope.app_id is not None:
            stmt = stmt.where(model.application_id == scope.app_id)
        if (d := db.scalar(stmt)) is not None:
            days.append(d)
    return min(days, default=None)


def data_bounds(db: Session, scope: Scope) -> tuple[date | None, date | None]:
    m = DailyAnalytics
    stmt = select(func.min(m.day), func.max(m.day)).where(
        m.workspace_id == scope.workspace_id, m.provider.in_(scope.providers)
    )
    return tuple(db.execute(stmt).one())  # type: ignore[return-value]


def app_names(db: Session, workspace_id: int) -> dict[int, Application]:
    return {a.id: a for a in db.scalars(select(Application).where(Application.workspace_id == workspace_id))}
