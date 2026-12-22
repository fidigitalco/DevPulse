"""Deterministic insight rules. Same input → same output; no external calls."""

from app.insights.base import InsightContext
from app.schemas import InsightOut, InsightParam, InsightText
from app.services.analytics import churn_rate, pct_change

SEVERITY_ORDER = {"negative": 0, "warning": 1, "positive": 2, "neutral": 3}


def _money(minor: float, currency: str) -> str:
    symbol = "$" if currency == "USD" else f"{currency} "
    return f"{symbol}{minor / 100:,.0f}"


def _pct(x: float) -> str:
    return f"{x * 100:+,.1f}%"  # "+1,083.3%", like the dashboard's formatChange


def _tx(
    title: str, body: list[str], metric_key: str | None, **params: tuple[str, float | int | str]
) -> InsightText:
    """Translation keys (under ``insight.``) plus typed raw values for client-side localisation."""
    return InsightText(
        title=f"insight.{title}",
        body=[f"insight.{b}" for b in body],
        metric=f"insight.{metric_key}" if metric_key else None,
        params={k: InsightParam(type=t, value=v) for k, (t, v) in params.items()},
    )


class RuleBasedInsightProvider:
    name = "rules-v1"
    description = (
        "Deterministic rules comparing the selected period with the previous period of equal length. "
        "No AI model is involved."
    )

    def generate(self, ctx: InsightContext) -> list[InsightOut]:
        out: list[InsightOut] = []
        rules = (
            self._revenue_trend,
            self._concentration,
            self._cancellations,
            self._ads,
            self._refunds,
            self._mrr,
            self._fastest_growing_app,
        )
        for rule in rules:
            res = rule(ctx)
            if res:
                out.append(res)
        return sorted(out, key=lambda i: SEVERITY_ORDER[i.severity])

    def _revenue_trend(self, ctx: InsightContext) -> InsightOut | None:
        cur, prev = ctx.revenue.total.gross, ctx.revenue_prev.total.gross
        ch = pct_change(cur, prev)
        if ch is None:
            return None
        if abs(ch) < 0.02:
            return InsightOut(
                id="revenue-stable",
                severity="neutral",
                category="revenue",
                title="Revenue is stable",
                body=f"Gross revenue of {_money(cur, ctx.currency)} is within 2% of the previous period.",
                metric_label="Gross revenue",
                metric_value=_pct(ch),
                link="/revenue",
                i18n=_tx(
                    "revenue-stable.title",
                    ["revenue-stable.body"],
                    "revenue.metric",
                    cur=("money", cur),
                    metric=("change", ch),
                ),
            )
        up = ch > 0
        return InsightOut(
            id="revenue-trend",
            severity="positive" if up else "negative",
            category="revenue",
            title=f"Revenue {'increased' if up else 'decreased'} compared with the previous period",
            body=f"Gross revenue was {_money(cur, ctx.currency)} versus {_money(prev, ctx.currency)} "
            f"in the previous {ctx.period.days}-day period.",
            metric_label="Gross revenue",
            metric_value=_pct(ch),
            link="/revenue",
            i18n=_tx(
                "revenue-up.title" if up else "revenue-down.title",
                ["revenue-trend.body"],
                "revenue.metric",
                cur=("money", cur),
                prev=("money", prev),
                days=("int", ctx.period.days),
                metric=("change", ch),
            ),
        )

    def _concentration(self, ctx: InsightContext) -> InsightOut | None:
        total = ctx.revenue.total.gross
        if not total or len(ctx.revenue.by_app) < 2:
            return None
        app_id, top = max(ctx.revenue.by_app.items(), key=lambda kv: kv[1].gross)
        share = top.gross / total
        if share < 0.4:
            return None
        name = ctx.app_names.get(app_id, "One application")
        return InsightOut(
            id="revenue-concentration",
            severity="warning" if share >= 0.6 else "neutral",
            category="applications",
            title=f"{name} generated most of the revenue"
            if share >= 0.5
            else f"{name} is your top revenue source",
            body=f"{name} accounts for {share * 100:.0f}% of gross revenue. "
            + (
                "A high dependency on one app increases risk."
                if share >= 0.6
                else "It is the largest contributor in the portfolio."
            ),
            metric_label="Revenue share",
            metric_value=f"{share * 100:.0f}%",
            link=f"/applications/{app_id}",
            i18n=_tx(
                "concentration-major.title" if share >= 0.5 else "concentration-top.title",
                [
                    "concentration.body",
                    "concentration.risk" if share >= 0.6 else "concentration.largest",
                ],
                "concentration.metric",
                app=("text", name),
                share=("percent0", share),
                metric=("percent0", share),
            ),
        )

    def _cancellations(self, ctx: InsightContext) -> InsightOut | None:
        cur, prev = ctx.subs.cancellations, ctx.subs_prev.cancellations
        ch = pct_change(cur, prev)
        if ch is None or abs(ch) < 0.1:
            return None
        churn = churn_rate(cur, ctx.subs.active_start, ctx.period.days)
        churn_txt = f" 30-day churn is {churn * 100:.1f}%." if churn is not None else ""
        body = ["cancellations.body"] + (["cancellations.churn"] if churn is not None else [])
        params = {"cur": ("int", cur), "prev": ("int", prev), "metric": ("change", ch)}
        if churn is not None:
            params["churn"] = ("percent", churn)
        if ch > 0:
            return InsightOut(
                id="cancellations-up",
                severity="negative",
                category="subscriptions",
                title="Subscription cancellations increased",
                body=f"{cur:,} cancellations versus {prev:,} in the previous period.{churn_txt}",
                metric_label="Cancellations",
                metric_value=_pct(ch),
                link="/subscriptions",
                i18n=_tx("cancellations-up.title", body, "cancellations.metric", **params),
            )
        return InsightOut(
            id="cancellations-down",
            severity="positive",
            category="subscriptions",
            title="Fewer subscription cancellations",
            body=f"{cur:,} cancellations versus {prev:,} in the previous period.{churn_txt}",
            metric_label="Cancellations",
            metric_value=_pct(ch),
            link="/subscriptions",
            i18n=_tx("cancellations-down.title", body, "cancellations.metric", **params),
        )

    def _ads(self, ctx: InsightContext) -> InsightOut | None:
        ch = pct_change(ctx.ads.earnings, ctx.ads_prev.earnings)
        if ch is None or abs(ch) < 0.05:
            return None
        ecpm_ch = pct_change(ctx.ads.ecpm, ctx.ads_prev.ecpm)
        imp_ch = pct_change(ctx.ads.impressions, ctx.ads_prev.impressions)
        driver = ""
        body = ["ads.body"]
        params = {
            "cur": ("money", ctx.ads.earnings),
            "prev": ("money", ctx.ads_prev.earnings),
            "metric": ("change", ch),
        }
        if ecpm_ch is not None and imp_ch is not None:
            by_ecpm = abs(ecpm_ch) >= abs(imp_ch)
            driver = (
                f" Main driver: eCPM ({_pct(ecpm_ch)})."
                if by_ecpm
                else f" Main driver: impressions ({_pct(imp_ch)})."
            )
            body.append("ads.driverEcpm" if by_ecpm else "ads.driverImpressions")
            params["change"] = ("change", ecpm_ch if by_ecpm else imp_ch)
        down = ch < 0
        return InsightOut(
            id="ads-trend",
            severity="negative" if down else "positive",
            category="advertising",
            title=f"Advertising revenue {'decreased' if down else 'increased'}",
            body=f"Estimated AdMob earnings were {_money(ctx.ads.earnings, ctx.currency)} versus "
            f"{_money(ctx.ads_prev.earnings, ctx.currency)}.{driver}",
            metric_label="Ad earnings",
            metric_value=_pct(ch),
            link="/advertising",
            i18n=_tx("ads-down.title" if down else "ads-up.title", body, "ads.metric", **params),
        )

    def _refunds(self, ctx: InsightContext) -> InsightOut | None:
        store = ctx.revenue.total.store_gross
        if not store:
            return None
        rate = ctx.revenue.total.refunds / store
        if rate < 0.03:
            return None
        return InsightOut(
            id="refund-rate",
            severity="warning",
            category="revenue",
            title="Refund rate is elevated",
            body=f"Refunds equal {rate * 100:.1f}% of store sales in this period.",
            metric_label="Refund rate",
            metric_value=f"{rate * 100:.1f}%",
            link="/revenue",
            i18n=_tx(
                "refund-rate.title",
                ["refund-rate.body"],
                "refund-rate.metric",
                rate=("percent", rate),
                metric=("percent", rate),
            ),
        )

    def _mrr(self, ctx: InsightContext) -> InsightOut | None:
        ch = pct_change(ctx.subs.mrr_end, ctx.subs_prev.mrr_end)
        if ch is None or abs(ch) < 0.01:
            return None
        return InsightOut(
            id="mrr-trend",
            severity="positive" if ch > 0 else "negative",
            category="subscriptions",
            title=f"MRR {'grew' if ch > 0 else 'declined'} to {_money(ctx.subs.mrr_end, ctx.currency)}",
            body=f"Monthly recurring revenue at the end of the period, versus "
            f"{_money(ctx.subs_prev.mrr_end, ctx.currency)} at the end of the previous period.",
            metric_label="MRR",
            metric_value=_pct(ch),
            link="/subscriptions",
            i18n=_tx(
                "mrr-up.title" if ch > 0 else "mrr-down.title",
                ["mrr.body"],
                "mrr.metric",
                cur=("money", ctx.subs.mrr_end),
                prev=("money", ctx.subs_prev.mrr_end),
                metric=("change", ch),
            ),
        )

    def _fastest_growing_app(self, ctx: InsightContext) -> InsightOut | None:
        best = None
        for app_id, t in ctx.revenue.by_app.items():
            prev = ctx.revenue_prev.by_app.get(app_id)
            ch = pct_change(t.gross, prev.gross if prev else None)
            if ch is not None and (best is None or ch > best[1]):
                best = (app_id, ch)
        if not best or best[1] < 0.05 or len(ctx.revenue.by_app) < 2:
            return None
        name = ctx.app_names.get(best[0], "An application")
        return InsightOut(
            id="fastest-app",
            severity="positive",
            category="applications",
            title=f"{name} is your fastest-growing app",
            body=f"Gross revenue for {name} grew faster than any other app in the portfolio.",
            metric_label="Revenue change",
            metric_value=_pct(best[1]),
            link=f"/applications/{best[0]}",
            i18n=_tx(
                "fastest-app.title",
                ["fastest-app.body"],
                "fastest-app.metric",
                app=("text", name),
                metric=("change", best[1]),
            ),
        )
