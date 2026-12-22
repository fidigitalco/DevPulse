"""Workspace lifecycle: creating a user's workspace and keeping its demo data current."""

from datetime import date

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.demo.seed import DEFAULT_NOTIFICATION_PREFS, _create_demo_apps, refresh_demo_metrics
from app.integrations import REGISTRY
from app.models import Application, Integration, User, Workspace, WorkspaceMember

__all__ = ["DEFAULT_NOTIFICATION_PREFS", "create_workspace_for_user", "ensure_demo_fresh"]


def create_workspace_for_user(db: Session, user: User, seed_demo: bool) -> Workspace:
    """Create a workspace owned by ``user``, with one record per integration.

    With ``seed_demo`` the workspace gets its own demo applications and metrics, exactly like
    the pre-authentication single workspace did. Commits.
    """
    ws = Workspace(name=f"{user.name}'s Studio"[:120], owner_id=user.id, timezone="UTC", currency="USD")
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner"))
    for provider, adapter in REGISTRY.items():
        demo = seed_demo and adapter.demo_supported
        db.add(Integration(workspace_id=ws.id, provider=provider, status="demo" if demo else "not_connected"))
    if seed_demo:
        _create_demo_apps(db, ws)
    db.commit()
    if seed_demo:
        refresh_demo_metrics(db, ws)
    return ws


def ensure_demo_fresh(db: Session, ws: Workspace, today: date | None = None) -> None:
    """Regenerate demo metrics once per day so the demo window always ends today.

    The conditional UPDATE claims the refresh: only the request whose UPDATE changes the row
    regenerates, so two simultaneous first requests of the day never both rewrite the data.
    Workspaces without demo applications are skipped (refresh_demo_metrics only touches
    rows flagged ``is_demo``).
    """
    today = today or date.today()
    if ws.demo_refreshed_on is not None and ws.demo_refreshed_on >= today:
        return
    claimed = db.execute(
        update(Workspace)
        .where(
            Workspace.id == ws.id,
            or_(Workspace.demo_refreshed_on.is_(None), Workspace.demo_refreshed_on < today),
        )
        .values(demo_refreshed_on=today)
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        db.refresh(ws)
        return
    has_demo_apps = db.scalar(
        select(func.count())
        .select_from(Application)
        .where(Application.workspace_id == ws.id, Application.demo_profile.is_not(None))
    )
    if has_demo_apps:
        refresh_demo_metrics(db, ws, today)  # commits, and sets demo_refreshed_on
    else:
        db.commit()
    db.refresh(ws)
