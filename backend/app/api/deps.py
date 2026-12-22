from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, Header, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.sessions import COOKIE_NAME, resolve_session
from app.config import get_settings
from app.db import get_db
from app.models import Application, AuthSession, User, Workspace, WorkspaceMember
from app.periods import Granularity, Period, PeriodError, resolve_period
from app.repositories.metrics import Scope, make_scope
from app.services.workspaces import ensure_demo_fresh

DB = Annotated[Session, Depends(get_db)]

NOT_AUTHENTICATED = "Not authenticated"


def unauthorized() -> HTTPException:
    return HTTPException(401, NOT_AUTHENTICATED, headers={"WWW-Authenticate": "Bearer"})


def token_from_request(request: Request) -> tuple[str | None, str | None]:
    """(token, source) from an ``Authorization: Bearer`` header or the session cookie."""
    auth = request.headers.get("authorization")
    if auth:
        scheme, _, value = auth.partition(" ")
        if scheme.lower() == "bearer" and value.strip():
            return value.strip(), "bearer"
        return None, None
    cookie = request.cookies.get(COOKIE_NAME)
    if cookie:
        return cookie, "cookie"
    return None, None


@dataclass(frozen=True)
class CurrentSession:
    session: AuthSession
    user: User


def get_current_session(request: Request, db: DB) -> CurrentSession:
    token, _ = token_from_request(request)
    resolved = resolve_session(db, token) if token else None
    if resolved is None:
        raise unauthorized()
    return CurrentSession(*resolved)


CurrentSessionDep = Annotated[CurrentSession, Depends(get_current_session)]


def get_current_user(current: CurrentSessionDep) -> User:
    return current.user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass(frozen=True)
class Membership:
    workspace: Workspace
    role: str


def get_membership(
    db: DB,
    user: CurrentUser,
    x_workspace_id: Annotated[int | None, Header(alias="X-Workspace-Id")] = None,
) -> Membership:
    """The workspace this request acts on: the one named by ``X-Workspace-Id``, or the user's first.

    Access is decided only by ``workspace_members``. Asking for a workspace the user is not a
    member of is refused with 403.
    """
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
    )
    if x_workspace_id is not None:
        row = db.execute(stmt.where(Workspace.id == x_workspace_id)).first()
        if row is None:
            raise HTTPException(403, "You do not have access to this workspace.")
    else:
        row = db.execute(stmt.order_by(WorkspaceMember.id)).first()
        if row is None:
            raise HTTPException(403, "Your account is not a member of any workspace.")
    ws, role = row
    ensure_demo_fresh(db, ws)
    return Membership(ws, role)


MembershipDep = Annotated[Membership, Depends(get_membership)]


def get_workspace(m: MembershipDep) -> Workspace:
    return m.workspace


WS = Annotated[Workspace, Depends(get_workspace)]


def require_owner(m: MembershipDep) -> Membership:
    if m.role != "owner":
        raise HTTPException(403, "Only the workspace owner can do this.")
    return m


OwnerMembership = Annotated[Membership, Depends(require_owner)]


class PeriodParams:
    def __init__(
        self,
        ws: WS,
        preset: Annotated[
            str, Query(pattern="^(today|7d|30d|this_month|last_month|1m|3m|6m|9m|12m|custom)$")
        ] = "30d",
        start: date | None = None,
        end: date | None = None,
        granularity: Annotated[Granularity, Query()] = "day",
    ):
        # "Today" is the workspace's reporting day; weeks start on its configured day.
        try:
            today = datetime.now(ZoneInfo(ws.timezone)).date()
        except (ZoneInfoNotFoundError, ValueError):
            today = None
        week_start = 6 if ws.week_starts_on == "sunday" else 0
        try:
            p = resolve_period(preset, start, end, today)
        except PeriodError as e:
            raise HTTPException(422, str(e)) from e
        p = _within_plan(ws, preset, p, today or date.today())
        self.period: Period = replace(p, week_start=week_start)
        self.preset = preset
        self.granularity: Granularity = granularity


def _within_plan(ws: Workspace, preset: str, p: Period, today: date) -> Period:
    """The free plan shows a limited history. "This month" and "last month's worth" can start a day
    earlier in a 31-day month: those are shortened; an older range is refused."""
    from app.plans import history_start  # app.plans imports this module

    first = history_start(ws, today)
    if first is None or p.start >= first:
        return p
    if preset in ("this_month", "1m") and p.end >= first:
        return replace(p, start=first)
    days = get_settings().free_history_days
    raise HTTPException(402, f"The free plan shows the last {days} days. Upgrade to Pro to see older data.")


def build_scope(db: Session, ws: Workspace, app_id: int | None) -> Scope:
    from app.plans import free_app_ids  # app.plans imports this module

    if app_id is not None:
        app = db.get(Application, app_id)
        if app is None or app.workspace_id != ws.id:
            raise HTTPException(404, "Application not found")
    allowed = free_app_ids(db, ws)
    if allowed is not None and app_id is not None and app_id not in allowed:
        limit = get_settings().free_app_limit
        raise HTTPException(402, f"The free plan shows {limit} applications. Upgrade to Pro to see the rest.")
    return make_scope(db, ws.id, ws.currency, app_id, allowed)
