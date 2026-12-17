"""Plans and the modules each one unlocks.

The free plan shows the dashboard of one application. Pro opens every application, the revenue,
subscription, advertising and insight pages, and the audience and quality modules that are fed by
the DevPulse SDK. Data is collected on every plan, so upgrading shows history.
"""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.api.deps import WS
from app.config import get_settings
from app.models import Application, AppLink, Workspace

FREE_FEATURES = frozenset({"analytics"})
PRO_FEATURES = FREE_FEATURES | {
    "revenue", "subscriptions", "advertising", "insights",
    "users", "premium", "sources", "feedback", "crashes", "logs", "push",
}  # fmt: skip
PLAN_FEATURES = {"free": FREE_FEATURES, "pro": PRO_FEATURES}


def effective_plan(ws: Workspace, now: datetime | None = None) -> str:
    if get_settings().default_plan == "pro":
        return "pro"
    if ws.plan == "pro" and (ws.plan_until is None or ws.plan_until > (now or datetime.now())):
        return "pro"
    return "free"


def free_app_id(db: Session, ws: Workspace) -> int | None:
    """The only application whose figures the free plan shows; None when the plan has no limit.

    The oldest application linked to a live store wins, then demo applications, then the rest.
    0 (no application) when the workspace is empty.
    """
    if effective_plan(ws) == "pro":
        return None
    linked = select(AppLink.application_id).where(AppLink.application_id.is_not(None))
    rank = case((Application.id.in_(linked), 0), (Application.is_demo.is_(True), 1), else_=2)
    stmt = select(Application.id).where(Application.workspace_id == ws.id).order_by(rank, Application.id)
    return db.scalar(stmt.limit(1)) or 0


def features(ws: Workspace) -> list[str]:
    return sorted(PLAN_FEATURES[effective_plan(ws)])


def require_feature(feature: str):
    def dep(ws: WS) -> Workspace:
        if feature not in PLAN_FEATURES[effective_plan(ws)]:
            raise HTTPException(402, f"The {feature} module is part of the Pro plan.")
        return ws

    return Annotated[Workspace, Depends(dep)]
