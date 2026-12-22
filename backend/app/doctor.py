"""Health report of a running installation: ``python -m app.cli doctor``.

Prints what decides whether syncs run and how applications are linked: the scheduler setting,
each live integration (status, whether credentials are stored and can be decrypted, app links,
last runs and their errors) and each application (creator, bundle id, links, live data sources).
Safe to share: no secrets or tokens are printed (application names are).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AdMetric,
    Application,
    AppLink,
    DailyAnalytics,
    Integration,
    RevenueRecord,
    SubscriptionSnapshot,
    SyncRun,
    Workspace,
)
from app.security import CredentialDecryptError, decrypt_credentials

LIVE_DATA = (RevenueRecord, SubscriptionSnapshot, AdMetric, DailyAnalytics)


def _decrypts(integration: Integration) -> str:
    if integration.credential is None:
        return "none stored"
    try:
        decrypt_credentials(integration.credential.ciphertext)
    except CredentialDecryptError:
        return "STORED BUT CANNOT BE DECRYPTED (DEVPULSE_SECRET_KEY changed?)"
    return "ok"


def doctor(db: Session, workspace_id: int | None = None) -> list[str]:
    cfg = get_settings()
    out = [
        f"now (server)        {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"scheduler_enabled   {cfg.scheduler_enabled}"
        + ("" if cfg.scheduler_enabled else "  <- syncs only run via `python -m app.cli sync` from cron"),
        f"sync_interval_hours {cfg.sync_interval_hours}",
        f"database            {db.get_bind().dialect.name}",
    ]
    stmt = select(Workspace).order_by(Workspace.id)
    if workspace_id is not None:
        stmt = stmt.where(Workspace.id == workspace_id)
    for ws in db.scalars(stmt):
        integrations = db.scalars(
            select(Integration).where(
                Integration.workspace_id == ws.id, Integration.status.in_(("connected", "error"))
            )
        ).all()
        if not integrations and workspace_id is None:
            continue
        out += ["", f"== workspace {ws.id} ({ws.plan})"]
        for i in integrations:
            links = db.scalar(select(func.count()).select_from(AppLink).where(AppLink.integration_id == i.id))
            synced = f"{i.last_synced_at:%Y-%m-%d %H:%M}" if i.last_synced_at else "never"
            out.append(
                f"  {i.provider}: status={i.status} credentials={_decrypts(i)} links={links} "
                f"last_synced_at={synced}"
            )
            if i.backfill_requested:
                out.append("    backfill requested for the next sync")
            runs = db.scalars(
                select(SyncRun).where(SyncRun.integration_id == i.id).order_by(SyncRun.id.desc()).limit(3)
            )
            for r in runs:
                err = f" error={r.error[:300]}" if r.error else ""
                out.append(f"    run {r.started_at:%Y-%m-%d %H:%M} {r.status}{err}")
        sources: dict[int, set[str]] = defaultdict(set)
        for model in LIVE_DATA:
            for a, p in db.execute(
                select(model.application_id, model.provider)
                .where(model.workspace_id == ws.id, model.is_demo.is_(False))
                .distinct()
            ):
                sources[a].add(p)
        linked: dict[int, list[str]] = defaultdict(list)
        for a, p, ref in db.execute(
            select(AppLink.application_id, Integration.provider, AppLink.external_ref)
            .join(Integration, Integration.id == AppLink.integration_id)
            .where(Integration.workspace_id == ws.id)
        ):
            linked[a].append(f"{p}:{ref.split(':', 1)[-1][:40]}")
        for app in db.scalars(
            select(Application)
            .where(Application.workspace_id == ws.id, Application.is_demo.is_(False))
            .order_by(Application.id)
        ):
            out.append(
                f'  app {app.id} "{app.name}" created_by={app.created_by or "-"} '
                f'bundle_id={app.bundle_id or "-"} '
                f"category={app.category} platforms={','.join(app.platforms or [])}"
            )
            out.append(f"    links: {', '.join(linked[app.id]) or 'NONE'}")
            out.append(f"    live data from: {', '.join(sorted(sources[app.id])) or '-'}")
    return out
