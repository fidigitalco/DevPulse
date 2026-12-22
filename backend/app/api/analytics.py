from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DB, WS, PeriodParams, build_scope
from app.config import get_settings
from app.insights import InsightContext, get_insight_provider
from app.insights.anthropic_ai import AnthropicInsightProvider
from app.plans import features, require_feature
from app.repositories.metrics import app_names
from app.schemas import AnalyticsResponse, InsightsResponse
from app.services import analytics as svc

router = APIRouter(prefix="/api/analytics", tags=["analytics"])
AppFilter = Annotated[int | None, Query(alias="app_id")]


@router.get("/dashboard", response_model=AnalyticsResponse)
def dashboard(db: DB, ws: WS, pp: Annotated[PeriodParams, Depends()], app_id: AppFilter = None):
    scope = build_scope(db, ws, app_id)
    with_spend = "ad_spend" in features(ws)
    return svc.dashboard(db, ws, scope, pp.preset, pp.period, pp.granularity, with_spend=with_spend)


@router.get("/revenue", response_model=AnalyticsResponse)
def revenue(
    db: DB,
    ws: require_feature("revenue"),
    pp: Annotated[PeriodParams, Depends()],
    app_id: AppFilter = None,
):
    return svc.revenue(db, ws, build_scope(db, ws, app_id), pp.preset, pp.period, pp.granularity)


@router.get("/subscriptions", response_model=AnalyticsResponse)
def subscriptions(
    db: DB,
    ws: require_feature("subscriptions"),
    pp: Annotated[PeriodParams, Depends()],
    app_id: AppFilter = None,
):
    return svc.subscriptions(db, ws, build_scope(db, ws, app_id), pp.preset, pp.period, pp.granularity)


@router.get("/advertising", response_model=AnalyticsResponse)
def advertising(
    db: DB,
    ws: require_feature("advertising"),
    pp: Annotated[PeriodParams, Depends()],
    app_id: AppFilter = None,
):
    return svc.advertising(db, ws, build_scope(db, ws, app_id), pp.preset, pp.period, pp.granularity)


@router.get("/ad-spend", response_model=AnalyticsResponse)
def ad_spend(
    db: DB,
    ws: require_feature("ad_spend"),
    pp: Annotated[PeriodParams, Depends()],
    app_id: AppFilter = None,
):
    return svc.ad_spend(db, ws, build_scope(db, ws, app_id), pp.preset, pp.period, pp.granularity)


@router.get("/applications/{application_id}", response_model=AnalyticsResponse)
def application(db: DB, ws: WS, application_id: int, pp: Annotated[PeriodParams, Depends()]):
    return svc.application(db, ws, build_scope(db, ws, application_id), pp.preset, pp.period, pp.granularity)


@router.get("/insights", response_model=InsightsResponse)
def insights(
    db: DB,
    ws: require_feature("insights"),
    pp: Annotated[PeriodParams, Depends()],
    app_id: AppFilter = None,
    lang: Annotated[str, Query(max_length=8, pattern="^[a-zA-Z-]+$")] = "en",
):
    scope = build_scope(db, ws, app_id)
    p, prev = pp.period, pp.period.previous()
    ctx = InsightContext(
        period=p,
        revenue=svc.load_revenue(db, scope, p),
        revenue_prev=svc.load_revenue(db, scope, prev),
        subs=svc.load_subscriptions(db, scope, p),
        subs_prev=svc.load_subscriptions(db, scope, prev),
        ads=svc.load_ads(db, scope, p),
        ads_prev=svc.load_ads(db, scope, prev),
        app_names={k: v.name for k, v in app_names(db, ws.id).items()},
        currency=ws.currency,
        lang=lang.split("-")[0].lower(),
    )
    provider = get_insight_provider(get_settings().insights_provider)
    fallback = None
    if isinstance(provider, AnthropicInsightProvider):
        cache_scope = f"{ws.id}:{app_id}:{ws.currency}:{','.join(sorted(scope.providers))}"
        items, fallback = provider.generate_with_meta(ctx, cache_scope)
    else:
        items = provider.generate(ctx)
    return InsightsResponse(
        period=svc.period_out(pp.preset, p, pp.granularity),
        generator=provider.name if fallback is None else "rules",
        generator_description=provider.description,
        ai=provider.name == "anthropic" and fallback is None,
        fallback_reason=fallback,
        is_demo=scope.is_demo and bool(items),
        insights=items,
    )
