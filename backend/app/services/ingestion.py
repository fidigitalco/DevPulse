"""Ingestion: the single write path for normalized provider records.

De-duplication rule
-------------------
Revenue records are keyed by ``(workspace_id, transaction_ref)`` where
``transaction_ref`` is the canonical *store* transaction identifier. When two
integrations report the same transaction (RevenueCat re-reports App Store, Google Play
and Stripe purchases), the first one stored wins and later copies are counted as
``duplicates_skipped``. Store-native providers are ingested before aggregators, so the
store's own figures (with its exact commission) take precedence. A provider that reports a
transaction it stored before updates that record (stores revise figures, and a corrected parser
may reclassify a purchase as a subscription). A subscription is never turned back into a one-time
purchase: that only happens when the evidence for it (an SDK user's premium end day, a renewal in a
later report) is no longer in the window that was read.

Daily snapshot tables (subscriptions, ads, app analytics) are keyed by
``(application_id, provider, day)`` and are upserted, so re-syncing a day replaces it
rather than adding to it.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Integration, RevenueRecord, SyncRun

# Lower number = ingested first = wins a duplicate conflict.
PROVIDER_PRECEDENCE = {
    "app_store_connect": 0,
    "google_play_console": 0,
    "stripe": 0,
    "paddle": 0,
    "lemon_squeezy": 0,
    "admob": 0,
    "revenuecat": 10,
}


@dataclass
class IngestStats:
    received: int = 0
    inserted: int = 0
    duplicates: int = 0


def ingest_revenue(
    db: Session, workspace_id: int, provider: str, records: Iterable[dict], is_demo: bool
) -> IngestStats:
    """Insert revenue records, skipping any whose transaction_ref already exists."""
    rows = list(records)
    stats = IngestStats(received=len(rows))
    if not rows:
        return stats
    refs = [r["transaction_ref"] for r in rows]
    existing: dict[str, tuple[int, str, str]] = {}
    for chunk_start in range(0, len(refs), 900):  # stay under SQLite's parameter limit
        chunk = refs[chunk_start : chunk_start + 900]
        for rid, ref, owner, kind in db.execute(
            select(
                RevenueRecord.id, RevenueRecord.transaction_ref, RevenueRecord.provider, RevenueRecord.kind
            ).where(RevenueRecord.workspace_id == workspace_id, RevenueRecord.transaction_ref.in_(chunk))
        ):
            existing[ref] = (rid, owner, kind)
    to_insert = []
    seen: set[str] = set()
    for r in rows:
        ref = r["transaction_ref"]
        if ref in seen:
            stats.duplicates += 1
            continue
        seen.add(ref)  # also guards against duplicates within the same batch
        if ref in existing:
            rid, owner, old_kind = existing[ref]
            if owner == provider and not is_demo:
                kind = "subscription" if old_kind == "subscription" and r["kind"] == "purchase" else r["kind"]
                db.execute(
                    update(RevenueRecord)
                    .where(RevenueRecord.id == rid)
                    .values(
                        application_id=r["application_id"],
                        store=r["store"],
                        kind=kind,
                        occurred_on=r["occurred_on"],
                        amount_minor=r["amount_minor"],
                        fee_minor=r["fee_minor"],
                        currency=r["currency"],
                    )
                )
            stats.duplicates += 1
            continue
        to_insert.append({**r, "workspace_id": workspace_id, "provider": provider, "is_demo": is_demo})
    if to_insert:
        db.execute(RevenueRecord.__table__.insert(), to_insert)
    stats.inserted = len(to_insert)
    return stats


def record_sync_run(
    db: Session, integration: Integration, stats: IngestStats, started: datetime, is_demo: bool
) -> SyncRun:
    now = datetime.now()
    run = SyncRun(
        integration_id=integration.id,
        started_at=started,
        finished_at=now,
        status="succeeded",
        records_received=stats.received,
        records_inserted=stats.inserted,
        duplicates_skipped=stats.duplicates,
        is_demo=is_demo,
    )
    db.add(run)
    integration.last_synced_at = now
    integration.last_error = None
    return run
