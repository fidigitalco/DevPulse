"""Analytics calculations. All business logic for metrics lives here.

Definitions (also documented in docs/ANALYTICS.md):

* Gross revenue      = store sales (subscriptions + one-time purchases) + ad earnings.
* Refunds            = amount refunded to customers in the period.
* Commissions        = platform fees (App Store / Google Play / Stripe) net of fees returned on refunds.
* Net revenue        = gross − refunds − commissions.
* Ad earnings        = AdMob "estimated earnings", which are already net of Google's share, so
                       they carry no additional commission.
* Revenue growth     = (gross − previous gross) / previous gross.
* Active subs        = active subscriptions at the end of the period.
* MRR / ARR          = monthly recurring revenue at the end of the period, net of store
                       commission (App Store proceeds, Google Play after its fee) / MRR × 12.
* Churn rate         = cancellations ÷ active subscriptions at the start of the period, scaled to 30 days.
* ARPU               = average MRR ÷ average active subscriptions (monthly revenue per subscriber;
                       an annual payment counts as a twelfth per month, not all in one month).
* eCPM / CTR         = earnings ÷ impressions × 1000 / clicks ÷ impressions.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import Workspace
from app.periods import Granularity, Period, bucket_start, iter_buckets
from app.repositories import metrics as repo
from app.schemas import AnalyticsResponse, BreakdownItem, DataStatus, Kpi, PeriodOut, SeriesPoint

SOURCE_LABELS = {
    "app_store": "App Store",
    "google_play": "Google Play",
    "stripe": "Stripe",
    "admob": "AdMob",
}
SOURCES = tuple(SOURCE_LABELS)

ASSUMPTIONS_REVENUE = [
    "Gross revenue = store sales (subscriptions + one-time purchases) + AdMob estimated earnings.",
    "Net revenue = gross − refunds − platform commissions.",
    "Commissions are returned on refunded transactions, so refunds reduce the commission total.",
    "AdMob earnings are already net of Google's share; no additional commission is applied.",
    "Each store transaction is counted once. Copies reported by RevenueCat are de-duplicated by "
    "canonical transaction ID at ingestion time.",
]
ASSUMPTION_DEMO_FEES = "Demo commission rates: App Store 15%, Google Play 15%, Stripe ≈3.4% (2.9% + 30¢)."
ASSUMPTION_LIVE_FEES = (
    "Commissions are the fees each store reports. Apple's proceeds can also withhold VAT or other "
    "taxes, so an App Store deduction can be larger than its 15% or 30% commission."
)
ASSUMPTIONS_SUBS = [
    "Active subscriptions and MRR are end-of-period values. MRR is net of store commission.",
    "Churn rate = cancellations ÷ active subscriptions at the start of the period, scaled to 30 days.",
    "ARPU = average MRR ÷ average active subscriptions; annual plans count a twelfth per month.",
    "ARR = MRR × 12.",
]
ASSUMPTIONS_ADS = [
    "Earnings are AdMob estimated earnings and may be revised by Google after month end.",
    "eCPM = earnings ÷ impressions × 1,000. CTR = clicks ÷ impressions.",
]


def pct_change(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / abs(prev)


def safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


# ---------------------------------------------------------------- building blocks
@dataclass
class RevenueTotals:
    store_gross: int = 0
    subscription: int = 0
    purchases: int = 0
    refunds: int = 0
    commissions: int = 0
    ad_earnings: int = 0

    @property
    def gross(self) -> int:
        return self.store_gross + self.ad_earnings

    @property
    def net(self) -> int:
        return self.gross - self.refunds - self.commissions

    def add_store(self, kind: str, amount: int, fee: int) -> None:
        if kind == "refund":
            self.refunds += amount
        else:
            self.store_gross += amount
            if kind == "subscription":
                self.subscription += amount
            else:
                self.purchases += amount
        self.commissions += fee


@dataclass
class RevenueData:
    total: RevenueTotals = field(default_factory=RevenueTotals)
    by_day: dict[date, RevenueTotals] = field(default_factory=lambda: defaultdict(RevenueTotals))
    by_source: dict[str, RevenueTotals] = field(default_factory=lambda: defaultdict(RevenueTotals))
    by_app: dict[int, RevenueTotals] = field(default_factory=lambda: defaultdict(RevenueTotals))
    by_day_source: dict[tuple[date, str], int] = field(default_factory=lambda: defaultdict(int))


def load_revenue(db: Session, scope: repo.Scope, p: Period) -> RevenueData:
    data = RevenueData()
    for day, app_id, store, kind, amount, fee in repo.revenue_rows(db, scope, p.start, p.end):
        amount, fee = int(amount or 0), int(fee or 0)
        for t in (data.total, data.by_day[day], data.by_source[store], data.by_app[app_id]):
            t.add_store(kind, amount, fee)
        if kind != "refund":
            data.by_day_source[(day, store)] += amount
    for day, app_id, _imp, _clk, earnings in repo.ad_rows(db, scope, p.start, p.end):
        e = int(earnings or 0)
        for t in (data.total, data.by_day[day], data.by_source["admob"], data.by_app[app_id]):
            t.ad_earnings += e
        data.by_day_source[(day, "admob")] += e
    return data


@dataclass
class SubsData:
    active_start: int = 0
    active_end: int = 0
    mrr_end: int = 0
    new: int = 0
    cancellations: int = 0
    avg_active: float = 0.0
    daily_active: dict[date, int] = field(default_factory=dict)
    daily_mrr: dict[date, int] = field(default_factory=dict)
    daily_new: dict[date, int] = field(default_factory=lambda: defaultdict(int))
    daily_cancel: dict[date, int] = field(default_factory=lambda: defaultdict(int))
    by_app: dict[int, dict[str, float]] = field(default_factory=dict)
    by_provider: dict[str, dict[str, float]] = field(default_factory=dict)

    @property
    def has_data(self) -> bool:
        return bool(self.active_end or self.new or self.active_start)


SUBS_LOOKBACK_DAYS = 14


def load_subscriptions(db: Session, scope: repo.Scope, p: Period) -> SubsData:
    """Carry-forward daily state per (app, provider) so gaps never drop subscribers to zero.

    Stores publish snapshots one to three days late (and a failed sync leaves a longer gap), so
    the state at the start of the period is the latest snapshot within SUBS_LOOKBACK_DAYS before
    it, not only the one of the day before.
    """
    rows = repo.subscription_rows(db, scope, p.start - timedelta(days=SUBS_LOOKBACK_DAYS), p.end)
    by_day: dict[date, list] = defaultdict(list)
    for r in rows:
        by_day[r[0]].append(r)
    state: dict[tuple[int, str], tuple[int, int]] = {}
    out = SubsData()
    app_stats: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    prov_stats: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))

    def apply(day: date, in_period: bool) -> None:
        for _d, app_id, provider, active, new, cancels, mrr in by_day.get(day, []):
            if in_period:
                out.new += new
                out.cancellations += cancels
                out.daily_new[day] += new
                out.daily_cancel[day] += cancels
                for s in (app_stats[app_id], prov_stats[provider]):
                    s["new"] += new
                    s["cancellations"] += cancels
            state[(app_id, provider)] = (active, mrr)

    for back in range(SUBS_LOOKBACK_DAYS, 0, -1):
        apply(p.start - timedelta(days=back), in_period=False)
    for (app_id, provider), (active, _mrr) in state.items():
        for s in (app_stats[app_id], prov_stats[provider]):
            s["active_start"] += active
    out.active_start = sum(a for a, _ in state.values())
    d = p.start
    total_active = 0
    while d <= p.end:
        apply(d, in_period=True)
        out.daily_active[d] = sum(a for a, _ in state.values())
        out.daily_mrr[d] = sum(m for _, m in state.values())
        total_active += out.daily_active[d]
        d += timedelta(days=1)
    out.avg_active = total_active / p.days
    out.active_end = out.daily_active.get(p.end, 0)
    out.mrr_end = out.daily_mrr.get(p.end, 0)
    for (app_id, provider), (active, mrr) in state.items():
        for s in (app_stats[app_id], prov_stats[provider]):
            s["active"] += active
            s["mrr"] += mrr
    out.by_app = {k: dict(v) for k, v in app_stats.items()}
    out.by_provider = {k: dict(v) for k, v in prov_stats.items()}
    return out


def churn_rate(cancellations: int, active_start: int, days: int) -> float | None:
    r = safe_div(cancellations, active_start)
    return None if r is None else r * 30 / days


def arpu(s: SubsData) -> float | None:
    """Monthly revenue per subscriber: average MRR ÷ average active subscriptions."""
    if not s.daily_mrr:
        return None
    avg_mrr = sum(s.daily_mrr.values()) / len(s.daily_mrr)
    return safe_div(avg_mrr, s.avg_active)


@dataclass
class AdsData:
    impressions: int = 0
    clicks: int = 0
    earnings: int = 0
    by_day: dict[date, list[int]] = field(default_factory=lambda: defaultdict(lambda: [0, 0, 0]))
    by_app: dict[int, list[int]] = field(default_factory=lambda: defaultdict(lambda: [0, 0, 0]))

    @property
    def ecpm(self) -> float | None:
        r = safe_div(self.earnings, self.impressions)
        return None if r is None else r * 1000

    @property
    def ctr(self) -> float | None:
        return safe_div(self.clicks, self.impressions)


def load_ads(db: Session, scope: repo.Scope, p: Period) -> AdsData:
    out = AdsData()
    for day, app_id, imp, clk, earn in repo.ad_rows(db, scope, p.start, p.end):
        imp, clk, earn = int(imp or 0), int(clk or 0), int(earn or 0)
        out.impressions += imp
        out.clicks += clk
        out.earnings += earn
        for agg in (out.by_day[day], out.by_app[app_id]):
            agg[0] += imp
            agg[1] += clk
            agg[2] += earn
    return out


@dataclass
class EngagementData:
    downloads: int = 0
    new_customers: int = 0
    active_users_avg: float = 0
    # App Store listing (Analytics Reports): impressions, product page views, redownloads
    impressions: int = 0
    page_views: int = 0
    redownloads: int = 0
    by_day: dict[date, list[int]] = field(default_factory=lambda: defaultdict(lambda: [0] * 7))

    @property
    def has_store_data(self) -> bool:
        return bool(self.impressions or self.page_views or self.redownloads)


def load_engagement(db: Session, scope: repo.Scope, p: Period) -> EngagementData:
    out = EngagementData()
    for day, _app, *values in repo.daily_rows(db, scope, p.start, p.end):
        downloads, _dau, _sessions, new_customers, impressions, page_views, redownloads = (
            int(v or 0) for v in values
        )
        agg = out.by_day[day]
        for i, v in enumerate(
            (downloads, _dau, _sessions, new_customers, impressions, page_views, redownloads)
        ):
            agg[i] += v
        out.downloads += downloads
        out.new_customers += new_customers
        out.impressions += impressions
        out.page_views += page_views
        out.redownloads += redownloads
    if out.by_day:
        out.active_users_avg = sum(v[1] for v in out.by_day.values()) / p.days
    return out


# ------------------------------------------------------------------ helpers
def _bucketize(daily: dict[date, float], p: Period, g: Granularity, mode: str = "sum") -> dict[date, float]:
    """Aggregate a daily dict into buckets. mode='last' keeps the last day's value (stock metrics)."""
    out: dict[date, float] = {b: 0.0 for b in iter_buckets(p, g)}
    for d in sorted(daily):
        if p.start <= d <= p.end:
            b = bucket_start(d, g, p.week_start)
            out[b] = daily[d] if mode == "last" else out[b] + daily[d]
    return out


def _spark(daily: dict[date, float], p: Period, mode: str = "sum") -> list[float]:
    # Daily for short ranges, weekly beyond ~3 months, to keep sparklines legible.
    g: Granularity = "day" if p.days <= 92 else "week"
    return [round(v, 2) for v in _bucketize(daily, p, g, mode).values()]


def _bucket_end(b: date, g: Granularity) -> date:
    if g == "day":
        return b
    if g == "week":
        return b + timedelta(days=6)
    return (b.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _no_data_before(series: list[SeriesPoint], first: date | None, g: Granularity) -> list[SeriesPoint]:
    """Buckets that end before the first synced day are unknown, not zero: every value is None.

    A first sync loads a limited history (e.g. 90 days), so the earlier months of a 6-month view
    would otherwise read as real $0.00 months. Totals and KPIs are unchanged."""
    if first is None:
        return series
    for pt in series:
        if _bucket_end(pt.bucket, g) < first:
            pt.values = {k: None for k in pt.values}
    return series


def period_out(preset: str, p: Period, g: Granularity) -> PeriodOut:
    prev = p.previous()
    return PeriodOut(
        preset=preset,
        start=p.start,
        end=p.end,
        previous_start=prev.start,
        previous_end=prev.end,
        granularity=g,
    )


def _status(db: Session, scope: repo.Scope, has_data: bool) -> DataStatus:
    start, end = repo.data_bounds(db, scope) if scope.providers else (None, None)
    return DataStatus(
        has_data=has_data,
        is_demo=scope.is_demo and has_data,
        active_providers=sorted(scope.providers),
        data_start=start,
        data_end=end,
    )


def _share_items(values: dict[str, tuple[str, float, float | None]], extra=None) -> list[BreakdownItem]:
    total = sum(v[1] for v in values.values())
    items = [
        BreakdownItem(
            key=k,
            label=label,
            value=v,
            previous=prev,
            share=safe_div(v, total),
            extra=(extra or {}).get(k, {}),
        )
        for k, (label, v, prev) in values.items()
    ]
    return sorted(items, key=lambda i: i.value, reverse=True)


def waterfall(t: RevenueTotals) -> list[BreakdownItem]:
    """Gross → refunds → commissions → net, in the order the deductions apply."""
    return [
        BreakdownItem(key="gross", label="Gross revenue", value=t.gross),
        BreakdownItem(key="refunds", label="Refunds", value=-t.refunds),
        BreakdownItem(key="commissions", label="Commissions", value=-t.commissions),
        BreakdownItem(key="net", label="Net revenue", value=t.net),
    ]


def _app_label(apps, app_id: int) -> str:
    a = apps.get(app_id)
    return a.name if a else f"App #{app_id}"


# ----------------------------------------------------------------- endpoints
def dashboard(db: Session, ws: Workspace, scope: repo.Scope, preset: str, p: Period, g: Granularity):
    prev, prev2 = p.previous(), p.previous().previous()
    rev, rev_prev, rev_prev2 = (load_revenue(db, scope, x) for x in (p, prev, prev2))
    subs, subs_prev = load_subscriptions(db, scope, p), load_subscriptions(db, scope, prev)
    eng, eng_prev = load_engagement(db, scope, p), load_engagement(db, scope, prev)
    apps = repo.app_names(db, ws.id)

    growth = pct_change(rev.total.gross, rev_prev.total.gross)
    growth_prev = pct_change(rev_prev.total.gross, rev_prev2.total.gross)
    gross_daily = {d: t.gross for d, t in rev.by_day.items()}
    kpis = [
        Kpi(
            key="total_revenue",
            label="Total Revenue",
            unit="money",
            value=rev.total.gross,
            previous=rev_prev.total.gross,
            change_pct=pct_change(rev.total.gross, rev_prev.total.gross),
            spark=_spark(gross_daily, p),
        ),
        Kpi(
            key="net_revenue",
            label="Net Revenue",
            unit="money",
            value=rev.total.net,
            previous=rev_prev.total.net,
            change_pct=pct_change(rev.total.net, rev_prev.total.net),
            spark=_spark({d: t.net for d, t in rev.by_day.items()}, p),
        ),
        Kpi(
            key="active_subscriptions",
            label="Active Subscriptions",
            unit="count",
            value=subs.active_end,
            previous=subs_prev.active_end,
            change_pct=pct_change(subs.active_end, subs_prev.active_end),
            spark=_spark(subs.daily_active, p, "last"),
        ),
        Kpi(
            key="new_customers",
            label="New Customers",
            unit="count",
            value=eng.new_customers,
            previous=eng_prev.new_customers,
            change_pct=pct_change(eng.new_customers, eng_prev.new_customers),
            spark=_spark({d: v[3] for d, v in eng.by_day.items()}, p),
        ),
        Kpi(
            key="mrr",
            label="MRR",
            unit="money",
            value=subs.mrr_end,
            previous=subs_prev.mrr_end,
            change_pct=pct_change(subs.mrr_end, subs_prev.mrr_end),
            spark=_spark(subs.daily_mrr, p, "last"),
        ),
        Kpi(
            key="revenue_growth",
            label="Revenue Growth",
            unit="percent",
            value=growth,
            previous=growth_prev,
            change_pct=None if growth is None or growth_prev is None else growth - growth_prev,
        ),
    ]

    series = _no_data_before(_revenue_series(rev, p, g), repo.first_data_day(db, scope), g)
    breakdowns = {
        "sources": _share_items(
            {
                s: (SOURCE_LABELS[s], rev.by_source[s].gross, rev_prev.by_source[s].gross)
                for s in SOURCES
                if rev.by_source[s].gross or rev_prev.by_source[s].gross
            }
        ),
        "applications": _share_items(
            {str(a): (_app_label(apps, a), t.gross, rev_prev.by_app[a].gross) for a, t in rev.by_app.items()},
            extra={
                str(a): {
                    "net": t.net,
                    "color": apps[a].color if a in apps else None,
                    "active_subscriptions": subs.by_app.get(a, {}).get("active", 0),
                }
                for a, t in rev.by_app.items()
            },
        ),
        "waterfall": waterfall(rev.total),
    }
    has = bool(rev.total.gross or subs.has_data or eng.downloads)
    return AnalyticsResponse(
        period=period_out(preset, p, g),
        currency=ws.currency,
        status=_status(db, scope, has),
        kpis=kpis,
        series=series,
        breakdowns=breakdowns,
        assumptions=ASSUMPTIONS_REVENUE[:2],
    )


def _revenue_series(rev: RevenueData, p: Period, g: Granularity) -> list[SeriesPoint]:
    buckets: dict[date, dict[str, float]] = {
        b: {"gross": 0, "net": 0, "refunds": 0, "commissions": 0, **{s: 0 for s in SOURCES}}
        for b in iter_buckets(p, g)
    }
    for d, t in rev.by_day.items():
        b = buckets[bucket_start(d, g, p.week_start)]
        b["gross"] += t.gross
        b["net"] += t.net
        b["refunds"] += t.refunds
        b["commissions"] += t.commissions
    for (d, src), v in rev.by_day_source.items():
        buckets[bucket_start(d, g, p.week_start)][src] += v
    return [SeriesPoint(bucket=b, values=v) for b, v in buckets.items()]


def revenue(db: Session, ws: Workspace, scope: repo.Scope, preset: str, p: Period, g: Granularity):
    prev = p.previous()
    rev, rev_prev = load_revenue(db, scope, p), load_revenue(db, scope, prev)
    apps = repo.app_names(db, ws.id)
    t, tp = rev.total, rev_prev.total

    def k(key, label, cur, pre, unit="money", spark=None):
        return Kpi(
            key=key,
            label=label,
            unit=unit,
            value=cur,
            previous=pre,
            change_pct=pct_change(cur, pre)
            if unit != "percent"
            else (None if cur is None or pre is None else cur - pre),
            spark=spark or [],
        )

    growth = pct_change(t.gross, tp.gross)
    prev_growth = pct_change(tp.gross, load_revenue(db, scope, prev.previous()).total.gross)
    kpis = [
        k(
            "gross_revenue",
            "Gross Revenue",
            t.gross,
            tp.gross,
            spark=_spark({d: x.gross for d, x in rev.by_day.items()}, p),
        ),
        k(
            "net_revenue",
            "Net Revenue",
            t.net,
            tp.net,
            spark=_spark({d: x.net for d, x in rev.by_day.items()}, p),
        ),
        k("refunds", "Refunds", t.refunds, tp.refunds),
        k("commissions", "Platform Commissions", t.commissions, tp.commissions),
        k("ad_earnings", "Ad Earnings", t.ad_earnings, tp.ad_earnings),
        k("revenue_growth", "Revenue Growth", growth, prev_growth, unit="percent"),
    ]

    def detail(x: RevenueTotals) -> dict:
        return {"gross": x.gross, "refunds": x.refunds, "commissions": x.commissions, "net": x.net}

    breakdowns = {
        "sources": _share_items(
            {
                s: (SOURCE_LABELS[s], rev.by_source[s].gross, rev_prev.by_source[s].gross)
                for s in SOURCES
                if rev.by_source[s].gross or rev_prev.by_source[s].gross
            },
            extra={s: detail(rev.by_source[s]) for s in SOURCES},
        ),
        "applications": _share_items(
            {str(a): (_app_label(apps, a), x.gross, rev_prev.by_app[a].gross) for a, x in rev.by_app.items()},
            extra={
                str(a): {**detail(x), "color": apps[a].color if a in apps else None}
                for a, x in rev.by_app.items()
            },
        ),
        "types": _share_items(
            {
                "subscription": ("Subscriptions", t.subscription, tp.subscription),
                "purchase": ("One-time purchases", t.purchases, tp.purchases),
                "ads": ("Advertising", t.ad_earnings, tp.ad_earnings),
            }
        ),
        "waterfall": waterfall(t),
    }
    return AnalyticsResponse(
        period=period_out(preset, p, g),
        currency=ws.currency,
        status=_status(db, scope, bool(t.gross)),
        kpis=kpis,
        series=_no_data_before(_revenue_series(rev, p, g), repo.first_data_day(db, scope), g),
        breakdowns=breakdowns,
        # Demo rates only describe demo data; live figures are what the stores deducted.
        assumptions=[*ASSUMPTIONS_REVENUE, ASSUMPTION_DEMO_FEES if scope.is_demo else ASSUMPTION_LIVE_FEES],
    )


def subscriptions(db: Session, ws: Workspace, scope: repo.Scope, preset: str, p: Period, g: Granularity):
    prev = p.previous()
    s, sp = load_subscriptions(db, scope, p), load_subscriptions(db, scope, prev)
    apps = repo.app_names(db, ws.id)
    churn, churn_prev = (
        churn_rate(s.cancellations, s.active_start, p.days),
        churn_rate(sp.cancellations, sp.active_start, prev.days),
    )
    a, ap = arpu(s), arpu(sp)

    kpis = [
        Kpi(
            key="active_subscriptions",
            label="Active Subscriptions",
            unit="count",
            value=s.active_end,
            previous=sp.active_end,
            change_pct=pct_change(s.active_end, sp.active_end),
            spark=_spark(s.daily_active, p, "last"),
        ),
        Kpi(
            key="new_subscriptions",
            label="New Subscriptions",
            unit="count",
            value=s.new,
            previous=sp.new,
            change_pct=pct_change(s.new, sp.new),
            spark=_spark(s.daily_new, p),
        ),
        Kpi(
            key="cancellations",
            label="Cancellations",
            unit="count",
            value=s.cancellations,
            previous=sp.cancellations,
            change_pct=pct_change(s.cancellations, sp.cancellations),
            spark=_spark(s.daily_cancel, p),
        ),
        Kpi(
            key="churn_rate",
            label="Churn Rate (30-day)",
            unit="percent",
            value=churn,
            previous=churn_prev,
            change_pct=None if churn is None or churn_prev is None else churn - churn_prev,
        ),
        Kpi(
            key="mrr",
            label="MRR",
            unit="money",
            value=s.mrr_end,
            previous=sp.mrr_end,
            change_pct=pct_change(s.mrr_end, sp.mrr_end),
            spark=_spark(s.daily_mrr, p, "last"),
        ),
        Kpi(
            key="arr",
            label="ARR",
            unit="money",
            value=s.mrr_end * 12,
            previous=sp.mrr_end * 12,
            change_pct=pct_change(s.mrr_end, sp.mrr_end),
        ),
        Kpi(
            key="arpu",
            label="ARPU (monthly)",
            unit="money",
            value=a,
            previous=ap,
            change_pct=pct_change(a, ap),
        ),
    ]
    active_b = _bucketize(s.daily_active, p, g, "last")
    mrr_b = _bucketize(s.daily_mrr, p, g, "last")
    new_b = _bucketize(s.daily_new, p, g)
    cancel_b = _bucketize(s.daily_cancel, p, g)
    series = [
        SeriesPoint(
            bucket=b,
            values={
                "active": active_b[b],
                "mrr": mrr_b[b],
                "new": new_b[b],
                "cancellations": cancel_b[b],
                "net_change": new_b[b] - cancel_b[b],
            },
        )
        for b in active_b
    ]
    series = _no_data_before(series, repo.first_data_day(db, scope), g)

    def app_extra(st: dict[str, float]) -> dict:
        return {
            "mrr": st.get("mrr", 0),
            "new": st.get("new", 0),
            "cancellations": st.get("cancellations", 0),
            "churn_rate": churn_rate(int(st.get("cancellations", 0)), int(st.get("active_start", 0)), p.days),
        }

    provider_labels = {
        "app_store_connect": "App Store",
        "google_play_console": "Google Play",
        "stripe": "Stripe",
    }
    breakdowns = {
        "applications": _share_items(
            {
                str(k): (_app_label(apps, k), v.get("active", 0), sp.by_app.get(k, {}).get("active", 0))
                for k, v in s.by_app.items()
            },
            extra={
                str(k): {**app_extra(v), "color": apps[k].color if k in apps else None}
                for k, v in s.by_app.items()
            },
        ),
        "stores": _share_items(
            {
                k: (provider_labels.get(k, k), v.get("active", 0), sp.by_provider.get(k, {}).get("active", 0))
                for k, v in s.by_provider.items()
            },
            extra={k: app_extra(v) for k, v in s.by_provider.items()},
        ),
    }
    return AnalyticsResponse(
        period=period_out(preset, p, g),
        currency=ws.currency,
        status=_status(db, scope, s.has_data),
        kpis=kpis,
        series=series,
        breakdowns=breakdowns,
        assumptions=ASSUMPTIONS_SUBS,
    )


def advertising(db: Session, ws: Workspace, scope: repo.Scope, preset: str, p: Period, g: Granularity):
    prev = p.previous()
    ad, adp = load_ads(db, scope, p), load_ads(db, scope, prev)
    apps = repo.app_names(db, ws.id)
    earn_daily = {d: v[2] for d, v in ad.by_day.items()}
    kpis = [
        Kpi(
            key="impressions",
            label="Impressions",
            unit="count",
            value=ad.impressions,
            previous=adp.impressions,
            change_pct=pct_change(ad.impressions, adp.impressions),
            spark=_spark({d: v[0] for d, v in ad.by_day.items()}, p),
        ),
        Kpi(
            key="clicks",
            label="Clicks",
            unit="count",
            value=ad.clicks,
            previous=adp.clicks,
            change_pct=pct_change(ad.clicks, adp.clicks),
            spark=_spark({d: v[1] for d, v in ad.by_day.items()}, p),
        ),
        Kpi(
            key="ctr",
            label="CTR",
            unit="percent",
            value=ad.ctr,
            previous=adp.ctr,
            change_pct=None if ad.ctr is None or adp.ctr is None else ad.ctr - adp.ctr,
        ),
        Kpi(
            key="ecpm",
            label="eCPM",
            unit="money",
            value=ad.ecpm,
            previous=adp.ecpm,
            change_pct=pct_change(ad.ecpm, adp.ecpm),
        ),
        Kpi(
            key="earnings",
            label="Estimated Earnings",
            unit="money",
            value=ad.earnings,
            previous=adp.earnings,
            change_pct=pct_change(ad.earnings, adp.earnings),
            spark=_spark(earn_daily, p),
        ),
    ]
    buckets = {b: [0, 0, 0] for b in iter_buckets(p, g)}
    for d, (imp, clk, earn) in ad.by_day.items():
        b = buckets[bucket_start(d, g, p.week_start)]
        b[0] += imp
        b[1] += clk
        b[2] += earn
    series = [
        SeriesPoint(
            bucket=b,
            values={
                "impressions": v[0],
                "clicks": v[1],
                "earnings": v[2],
                "ecpm": (v[2] / v[0] * 1000) if v[0] else 0,
                "ctr": (v[1] / v[0]) if v[0] else 0,
            },
        )
        for b, v in buckets.items()
    ]
    series = _no_data_before(series, repo.first_data_day(db, scope), g)
    breakdowns = {
        "applications": _share_items(
            {
                str(k): (_app_label(apps, k), v[2], adp.by_app.get(k, [0, 0, 0])[2])
                for k, v in ad.by_app.items()
            },
            extra={
                str(k): {
                    "impressions": v[0],
                    "clicks": v[1],
                    "ecpm": (v[2] / v[0] * 1000) if v[0] else None,
                    "ctr": (v[1] / v[0]) if v[0] else None,
                    "color": apps[k].color if k in apps else None,
                }
                for k, v in ad.by_app.items()
            },
        ),
    }
    return AnalyticsResponse(
        period=period_out(preset, p, g),
        currency=ws.currency,
        status=_status(db, scope, bool(ad.impressions)),
        kpis=kpis,
        series=series,
        breakdowns=breakdowns,
        assumptions=ASSUMPTIONS_ADS,
    )


def _store_kpis(eng: EngagementData, prev: EngagementData, p: Period) -> list[Kpi]:
    """App Store listing funnel from Analytics Reports. Conversion = first-time downloads per
    product page view (a page-level rate; Apple's own conversion rate uses unique impressions)."""

    def conv(e: EngagementData) -> float | None:
        return e.downloads / e.page_views if e.page_views else None

    def count(key: str, label: str, idx: int, value: int, previous: int) -> Kpi:
        return Kpi(
            key=key,
            label=label,
            unit="count",
            value=value,
            previous=previous,
            change_pct=pct_change(value, previous),
            spark=_spark({d: v[idx] for d, v in eng.by_day.items()}, p),
        )

    c, cp = conv(eng), conv(prev)
    return [
        count("store_impressions", "Impressions", 4, eng.impressions, prev.impressions),
        count("page_views", "Product Page Views", 5, eng.page_views, prev.page_views),
        Kpi(
            key="page_conversion",
            label="Page → Download",
            unit="percent",
            value=c,
            previous=cp,
            change_pct=None if c is None or cp is None else c - cp,
        ),
        count("redownloads", "Redownloads", 6, eng.redownloads, prev.redownloads),
    ]


def application(db: Session, ws: Workspace, scope: repo.Scope, preset: str, p: Period, g: Granularity):
    """Per-application overview: revenue, subscriptions, ads and engagement in one payload."""
    prev = p.previous()
    rev, rev_prev = load_revenue(db, scope, p), load_revenue(db, scope, prev)
    s, sp = load_subscriptions(db, scope, p), load_subscriptions(db, scope, prev)
    ad, adp = load_ads(db, scope, p), load_ads(db, scope, prev)
    eng, eng_prev = load_engagement(db, scope, p), load_engagement(db, scope, prev)
    kpis = [
        Kpi(
            key="total_revenue",
            label="Total Revenue",
            unit="money",
            value=rev.total.gross,
            previous=rev_prev.total.gross,
            change_pct=pct_change(rev.total.gross, rev_prev.total.gross),
            spark=_spark({d: t.gross for d, t in rev.by_day.items()}, p),
        ),
        Kpi(
            key="net_revenue",
            label="Net Revenue",
            unit="money",
            value=rev.total.net,
            previous=rev_prev.total.net,
            change_pct=pct_change(rev.total.net, rev_prev.total.net),
        ),
        Kpi(
            key="active_subscriptions",
            label="Active Subscriptions",
            unit="count",
            value=s.active_end,
            previous=sp.active_end,
            change_pct=pct_change(s.active_end, sp.active_end),
            spark=_spark(s.daily_active, p, "last"),
        ),
        Kpi(
            key="mrr",
            label="MRR",
            unit="money",
            value=s.mrr_end,
            previous=sp.mrr_end,
            change_pct=pct_change(s.mrr_end, sp.mrr_end),
        ),
        Kpi(
            key="downloads",
            label="Downloads",
            unit="count",
            value=eng.downloads,
            previous=eng_prev.downloads,
            change_pct=pct_change(eng.downloads, eng_prev.downloads),
            spark=_spark({d: v[0] for d, v in eng.by_day.items()}, p),
        ),
        Kpi(
            key="ad_earnings",
            label="Ad Earnings",
            unit="money",
            value=ad.earnings,
            previous=adp.earnings,
            change_pct=pct_change(ad.earnings, adp.earnings),
        ),
    ]
    store_kpis = _store_kpis(eng, eng_prev, p) if eng.has_store_data or eng_prev.has_store_data else []
    rev_series = _revenue_series(rev, p, g)
    dl = _bucketize({d: v[0] for d, v in eng.by_day.items()}, p, g)
    dau_sum = _bucketize({d: v[1] for d, v in eng.by_day.items()}, p, g)
    days_in = _bucketize({d: 1 for d in eng.by_day}, p, g)
    active_b = _bucketize(s.daily_active, p, g, "last")
    for pt in rev_series:
        b = pt.bucket
        pt.values["downloads"] = dl.get(b, 0)
        pt.values["active_users"] = round(dau_sum.get(b, 0) / days_in[b]) if days_in.get(b) else 0
        pt.values["active_subscriptions"] = active_b.get(b, 0)
    rev_series = _no_data_before(rev_series, repo.first_data_day(db, scope), g)
    breakdowns = {
        "sources": _share_items(
            {
                src: (SOURCE_LABELS[src], rev.by_source[src].gross, rev_prev.by_source[src].gross)
                for src in SOURCES
                if rev.by_source[src].gross
            }
        ),
        "waterfall": waterfall(rev.total),
    }
    has = bool(rev.total.gross or s.has_data or eng.downloads)
    return AnalyticsResponse(
        period=period_out(preset, p, g),
        currency=ws.currency,
        status=_status(db, scope, has),
        kpis=kpis,
        store_kpis=store_kpis,
        series=rev_series,
        breakdowns=breakdowns,
        assumptions=[],
    )
