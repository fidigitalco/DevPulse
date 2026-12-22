"""In-process background jobs: daily live sync, FX refresh, anomaly alerts, weekly digests, daily
reports to Telegram / Slack / Discord and the SDK data retention purge.

Runs inside the API process (asyncio task started in the FastAPI lifespan), checking every
``TICK_SECONDS`` what is due. Blocking work runs in a worker thread with its own DB session.
Run exactly one API worker when the scheduler is enabled (the Docker image does), or set
``SCHEDULER_ENABLED=false`` and call ``python -m app.cli run`` from cron instead (``sync`` alone
skips FX, alerts and the retention purge).
"""

import asyncio
import logging
from datetime import date

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import Workspace

log = logging.getLogger(__name__)
TICK_SECONDS = 15 * 60


def run_jobs_once() -> dict:
    """One scheduler pass (also used by the CLI). Every job is independent and failure-tolerant."""
    from app.currency import latest_rate_day, refresh_rates
    from app.services.channels import send_due_reports
    from app.services.notify import check_anomalies, send_weekly_digest
    from app.services.sync import sync_all_due

    cfg = get_settings()
    report = {"fx": None, "synced": 0, "failed": 0, "alerts": 0, "digests": 0, "reports": 0, "purged": 0}
    with SessionLocal() as db:
        if cfg.fx_refresh_enabled and latest_rate_day(db) != date.today():
            try:
                report["fx"] = refresh_rates(db)
            except Exception as e:  # noqa: BLE001 - network may be unavailable; retried next tick
                db.rollback()
                log.warning("FX refresh failed: %s", e)
        # Retention runs first and on its own: a sync or notification failure must never leave
        # logs past LOG_RETENTION_DAYS in place (they did when a pass stopped early).
        try:
            from app.services.audience import purge_old_data

            report["purged"] = purge_old_data(db)
        except Exception:  # noqa: BLE001
            db.rollback()
            log.exception("SDK data retention purge failed")
        try:
            runs = sync_all_due(db)
        except Exception:  # noqa: BLE001 - one broken integration must not stop the other jobs
            db.rollback()
            log.exception("live sync pass failed")
            runs = []
        report["synced"] = sum(r.status == "succeeded" for r in runs)
        report["failed"] = sum(r.status == "failed" for r in runs)
        for ws in db.scalars(select(Workspace)).all():
            try:
                if any(r.status == "succeeded" for r in runs):
                    report["alerts"] += check_anomalies(db, ws)
                report["digests"] += int(send_weekly_digest(db, ws))
                report["reports"] += send_due_reports(db, ws)
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("notification jobs failed for workspace %s", ws.id)
    return report


async def scheduler_loop() -> None:
    await asyncio.sleep(5)  # let startup finish
    while True:
        try:
            report = await asyncio.to_thread(run_jobs_once)
            if report["synced"] or report["failed"] or report["fx"] or report["purged"]:
                log.info("scheduler: %s", report)
        except Exception:  # noqa: BLE001
            log.exception("scheduler pass failed")
        await asyncio.sleep(TICK_SECONDS)
