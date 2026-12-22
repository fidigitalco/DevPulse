"""Super admin: the operator of a DevPulse installation sees every customer account.

Access is granted by e-mail address in ``SUPERADMIN_EMAILS`` (server setting, comma-separated), so
it cannot be obtained from the web app. Everyone else gets 403; without a session the usual 401.
The views only count and list accounts: they never expose provider credentials, SDK keys or the
contents of a customer's analytics.
"""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.api.deps import DB, CurrentUser
from app.config import get_settings
from app.models import Application, AppUser, AuthSession, Integration, User, Workspace, WorkspaceMember
from app.plans import effective_plan
from app.schemas import Timestamp

router = APIRouter(prefix="/api/admin", tags=["admin"])


def is_superadmin(user: User) -> bool:
    return user.email.strip().lower() in get_settings().superadmin_email_set


def require_superadmin(user: CurrentUser) -> User:
    if not is_superadmin(user):
        raise HTTPException(403, "Super admin only.")
    return user


SuperAdmin = Annotated[User, Depends(require_superadmin)]


# ------------------------------------------------------------------------------------ schemas
class DayCount(BaseModel):
    day: date
    count: int


class Overview(BaseModel):
    users: int
    users_new_7d: int
    users_new_30d: int
    users_active_7d: int
    users_disabled: int
    workspaces: int
    workspaces_pro: int
    workspaces_live: int
    applications: int
    sdk_users: int
    default_plan: str
    signups: list[DayCount]


class OwnerOut(BaseModel):
    id: int
    name: str
    email: str
    is_active: bool
    last_login_at: Timestamp | None


class WorkspaceRow(BaseModel):
    id: int
    name: str
    created_at: Timestamp
    owner: OwnerOut | None
    plan: str
    plan_until: Timestamp | None
    effective_plan: str
    has_subscription: bool
    members: int
    applications: int
    live_integrations: list[str]
    sdk_users: int
    last_active_at: Timestamp | None


class PlanUpdate(BaseModel):
    plan: Literal["free", "pro"]
    until: date | None = None


class UserUpdate(BaseModel):
    is_active: bool


# ------------------------------------------------------------------------------------ helpers
def _counts_by_workspace(db, stmt) -> dict[int, int]:
    return {ws_id: n for ws_id, n in db.execute(stmt).all()}


def _rows(db, workspaces: list[Workspace], now: datetime) -> list[WorkspaceRow]:
    if not workspaces:
        return []
    ids = [w.id for w in workspaces]
    owners = {u.id: u for u in db.scalars(select(User).where(User.id.in_({w.owner_id for w in workspaces})))}
    members = _counts_by_workspace(
        db,
        select(WorkspaceMember.workspace_id, func.count())
        .where(WorkspaceMember.workspace_id.in_(ids))
        .group_by(WorkspaceMember.workspace_id),
    )
    apps = _counts_by_workspace(
        db,
        select(Application.workspace_id, func.count())
        .where(Application.workspace_id.in_(ids), Application.is_demo.is_(False))
        .group_by(Application.workspace_id),
    )
    sdk_users = _counts_by_workspace(
        db,
        select(AppUser.workspace_id, func.count())
        .join(Application, Application.id == AppUser.application_id)
        .where(AppUser.workspace_id.in_(ids), Application.is_demo.is_(False))
        .group_by(AppUser.workspace_id),
    )
    live: dict[int, list[str]] = {}
    for ws_id, provider in db.execute(
        select(Integration.workspace_id, Integration.provider)
        .where(Integration.workspace_id.in_(ids), Integration.status == "connected")
        .order_by(Integration.provider)
    ).all():
        live.setdefault(ws_id, []).append(provider)
    last_active = {
        ws_id: ts
        for ws_id, ts in db.execute(
            select(WorkspaceMember.workspace_id, func.max(AuthSession.last_used_at))
            .join(AuthSession, AuthSession.user_id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id.in_(ids))
            .group_by(WorkspaceMember.workspace_id)
        ).all()
    }
    out = []
    for w in workspaces:
        owner = owners.get(w.owner_id)
        out.append(
            WorkspaceRow(
                id=w.id,
                name=w.name,
                created_at=w.created_at,
                owner=OwnerOut(
                    id=owner.id,
                    name=owner.name,
                    email=owner.email,
                    is_active=owner.is_active,
                    last_login_at=owner.last_login_at,
                )
                if owner
                else None,
                plan=w.plan,
                plan_until=w.plan_until,
                effective_plan=effective_plan(w, now),
                has_subscription=bool(w.stripe_subscription_id),
                members=members.get(w.id, 0),
                applications=apps.get(w.id, 0),
                live_integrations=live.get(w.id, []),
                sdk_users=sdk_users.get(w.id, 0),
                last_active_at=last_active.get(w.id),
            )
        )
    return out


# ------------------------------------------------------------------------------------ routes
@router.get("/overview", response_model=Overview)
def overview(db: DB, _: SuperAdmin):
    now = datetime.now()
    today = now.date()
    since_30 = datetime.combine(today - timedelta(days=29), datetime.min.time())

    def count(stmt) -> int:
        return db.scalar(stmt) or 0

    users_with_password = User.password_hash.is_not(None)  # the pre-auth "Demo Studio" user cannot sign in
    signups = dict(
        db.execute(
            select(func.date(User.created_at), func.count())
            .where(users_with_password, User.created_at >= since_30)
            .group_by(func.date(User.created_at))
        ).all()
    )
    workspaces = list(db.scalars(select(Workspace)))
    return Overview(
        users=count(select(func.count()).select_from(User).where(users_with_password)),
        users_new_7d=count(
            select(func.count())
            .select_from(User)
            .where(users_with_password, User.created_at >= now - timedelta(days=7))
        ),
        users_new_30d=count(
            select(func.count()).select_from(User).where(users_with_password, User.created_at >= since_30)
        ),
        users_active_7d=count(
            select(func.count(func.distinct(AuthSession.user_id))).where(
                AuthSession.last_used_at >= now - timedelta(days=7)
            )
        ),
        users_disabled=count(
            select(func.count()).select_from(User).where(users_with_password, User.is_active.is_(False))
        ),
        workspaces=len(workspaces),
        workspaces_pro=sum(1 for w in workspaces if effective_plan(w, now) == "pro"),
        workspaces_live=count(
            select(func.count(func.distinct(Integration.workspace_id))).where(
                Integration.status == "connected"
            )
        ),
        applications=count(
            select(func.count()).select_from(Application).where(Application.is_demo.is_(False))
        ),
        sdk_users=count(
            select(func.count())
            .select_from(AppUser)
            .join(Application, Application.id == AppUser.application_id)
            .where(Application.is_demo.is_(False))
        ),
        default_plan=get_settings().default_plan,
        # SQLite returns the day as text, PostgreSQL as a date: normalise both.
        signups=[
            DayCount(day=d, count=int(signups.get(d, signups.get(d.isoformat(), 0))))
            for d in (today - timedelta(days=29 - i) for i in range(30))
        ],
    )


@router.get("/workspaces", response_model=list[WorkspaceRow])
def workspaces(
    db: DB,
    _: SuperAdmin,
    q: Annotated[str, Query(max_length=120)] = "",
    plan: Annotated[Literal["", "free", "pro"], Query()] = "",
):
    stmt = (
        select(Workspace)
        .outerjoin(User, User.id == Workspace.owner_id)
        .order_by(Workspace.created_at.desc(), Workspace.id.desc())
    )
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Workspace.name).like(like),
                func.lower(User.email).like(like),
                func.lower(User.name).like(like),
            )
        )
    now = datetime.now()
    rows = _rows(db, list(db.scalars(stmt).unique()), now)
    if plan:
        rows = [r for r in rows if r.effective_plan == plan]
    return rows


@router.patch("/workspaces/{workspace_id}/plan", response_model=WorkspaceRow)
def set_plan(workspace_id: int, body: PlanUpdate, db: DB, _: SuperAdmin):
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(404, "Workspace not found.")
    ws.plan = body.plan
    # "until" is the last paid day: access ends when it is over.
    ws.plan_until = (
        datetime.combine(body.until + timedelta(days=1), datetime.min.time())
        if body.plan == "pro" and body.until
        else None
    )
    db.commit()
    return _rows(db, [ws], datetime.now())[0]


@router.patch("/users/{user_id}", response_model=OwnerOut)
def set_user_active(user_id: int, body: UserUpdate, db: DB, admin: SuperAdmin):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    if user.id == admin.id and not body.is_active:
        raise HTTPException(400, "You cannot disable your own account.")
    user.is_active = body.is_active
    if not body.is_active:
        # Sign the user out everywhere at once.
        now = datetime.now()
        for s in db.scalars(
            select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        ):
            s.revoked_at = now
    db.commit()
    return OwnerOut(
        id=user.id,
        name=user.name,
        email=user.email,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
    )
