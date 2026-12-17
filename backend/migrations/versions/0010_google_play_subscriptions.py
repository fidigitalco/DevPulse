"""Google Play: correct subscription charges stored as one-time purchases.

* ``integrations.backfill_requested`` is set again for Google Play, so the next sync re-reads the
  backfill window with the corrected classification (product type in any case or language, offers,
  period-named SKUs, SDK premium end days) and derives active subscriptions, new subscriptions and
  new customers from the charges.
* Until that sync runs, stored Google Play "purchase" records are corrected in place when the
  evidence is already in the database:
  - a renewal order (``GPA.…..N``) or the first order it renews is a subscription;
  - a charge made one billing period (week, month, quarter, half year, year) before an Android SDK
    user's store premium end day bought that subscription (each end day explains one charge).
  Records that match neither are left alone, so one-time products stay one-time.

Revision ID: 0010_google_play_subscriptions
Revises: 0009_ever_premium
Create Date: 2026-12-17
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

import sqlalchemy as sa
from alembic import op

revision: str = "0010_google_play_subscriptions"
down_revision: str | None = "0009_ever_premium"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RENEWAL = re.compile(r"^(.+?)\.\.(\d+)$")
# (period, lowest, highest) days between a charge and the end of the period it pays for.
PERIOD_WINDOWS = ((7, 6, 8), (30, 27, 32), (91, 88, 94), (182, 178, 186), (365, 362, 368))


def _day(value) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE integrations SET backfill_requested = :t "
            "WHERE provider = 'google_play_console' AND status IN ('connected', 'error')"
        ),
        {"t": True},
    )

    records = conn.execute(
        sa.text(
            "SELECT id, application_id, transaction_ref, occurred_on FROM revenue_records "
            "WHERE provider = 'google_play_console' AND store = 'google_play' "
            "AND kind = 'purchase' AND is_demo = :f"
        ),
        {"f": False},
    ).all()
    if not records:
        return
    all_refs = conn.execute(
        sa.text(
            "SELECT transaction_ref FROM revenue_records "
            "WHERE provider = 'google_play_console' AND is_demo = :f"
        ),
        {"f": False},
    ).scalars()
    renewed = set()
    for ref in all_refs:
        m = RENEWAL.match(ref.removeprefix("gpsales:").removesuffix(":refund"))
        if m:
            renewed.add(m.group(1))

    fix: set[int] = set()
    pending: dict[int, list[tuple[int, str, date]]] = defaultdict(list)
    for rid, app_id, ref, occurred in records:
        order = ref.removeprefix("gpsales:")
        if RENEWAL.match(order) or order in renewed:
            fix.add(rid)
            continue
        day = _day(occurred)
        if day is not None:
            pending[app_id].append((rid, order, day))

    for app_id, charges in pending.items():
        ends = [
            d
            for (until,) in conn.execute(
                sa.text(
                    "SELECT premium_until FROM app_users WHERE application_id = :a "
                    "AND platform = 'android' AND premium_source = 'store' "
                    "AND premium_until IS NOT NULL AND is_demo = :f"
                ),
                {"a": app_id, "f": False},
            ).all()
            if (d := _day(until)) is not None
        ]
        candidates = []
        for rid, order, day in charges:
            for i, end in enumerate(ends):
                delta = (end - day).days
                for period, lo, hi in PERIOD_WINDOWS:
                    if lo <= delta <= hi:
                        candidates.append((abs(delta - period), day, rid, order, i))
        used_ends: set[int] = set()
        used_orders: set[str] = set()
        for _dist, _when, _rid, order, i in sorted(candidates):
            if i in used_ends or order in used_orders:
                continue
            used_ends.add(i)
            used_orders.add(order)
            # The provisional (sales report) and final (earnings) record of one order are the same charge.
            fix.update(r for r, o, _d in charges if o == order)

    for rid in fix:
        conn.execute(sa.text("UPDATE revenue_records SET kind = 'subscription' WHERE id = :id"), {"id": rid})


def downgrade() -> None:
    # The corrected classification is kept: the purchases it replaced were wrong.
    pass
