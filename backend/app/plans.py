"""Plans and the modules each one unlocks.

The free plan shows the dashboard of the first applications (FREE_APP_LIMIT, two by default) over
the last FREE_HISTORY_DAYS days. Pro opens every application, the whole history, the revenue,
subscription, advertising, ad spend and insight pages, store reviews, message channels, and the
audience and quality modules that are fed by the DevPulse SDK. Data is collected on every plan, so
upgrading shows history. Every limit is enforced here and in ``app.api.deps``, not in the browser.
"""

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.api.deps import WS
from app.config import get_settings
from app.models import Application, AppLink, Workspace

FREE_FEATURES = frozenset({"analytics"})
PRO_FEATURES = FREE_FEATURES | {
    "revenue", "subscriptions", "advertising", "ad_spend", "insights", "reviews", "channels",
    "users", "premium", "sources", "feedback", "crashes", "logs", "push", "live_alerts",
}  # fmt: skip
PLAN_FEATURES = {"free": FREE_FEATURES, "pro": PRO_FEATURES}


def effective_plan(ws: Workspace, now: datetime | None = None) -> str:
    if get_settings().default_plan == "pro":
        return "pro"
    if ws.plan == "pro" and (ws.plan_until is None or ws.plan_until > (now or datetime.now())):
        return "pro"
    return "free"


def free_app_ids(db: Session, ws: Workspace) -> frozenset[int] | None:
    """The applications whose figures the free plan shows; None when the plan has no limit.

    The oldest applications linked to a live store win, then demo applications, then the rest.
    """
    if effective_plan(ws) == "pro":
        return None
    linked = select(AppLink.application_id).where(AppLink.application_id.is_not(None))
    rank = case((Application.id.in_(linked), 0), (Application.is_demo.is_(True), 1), else_=2)
    stmt = select(Application.id).where(Application.workspace_id == ws.id).order_by(rank, Application.id)
    return frozenset(db.scalars(stmt.limit(get_settings().free_app_limit)))


def history_start(ws: Workspace, today: date) -> date | None:
    """The first day the plan shows; None when the plan has no limit."""
    if effective_plan(ws) == "pro":
        return None
    return today - timedelta(days=get_settings().free_history_days - 1)


def features(ws: Workspace) -> list[str]:
    return sorted(PLAN_FEATURES[effective_plan(ws)])


def require_feature(feature: str):
    def dep(ws: WS) -> Workspace:
        if feature not in PLAN_FEATURES[effective_plan(ws)]:
            raise HTTPException(402, f"The {feature} module is part of the Pro plan.")
        return ws

    return Annotated[Workspace, Depends(dep)]
