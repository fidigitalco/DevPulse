"""Re-read store history after the 22.12.2026 subscription fixes.

* Google Play loaded 90 days on the first sync, so six-month and yearly views showed earlier months
  as $0. It now loads a year (its reports are monthly files).
* App Store new subscriptions and cancellations were never counted; they now come from the
  subscription event report.
* Google Play MRR is now net of Google's fee, like App Store proceeds, and a subscription that got
  a new order id is no longer a lapse plus a new subscription.

Ask connected App Store and Google Play integrations for one full backfill.

Revision ID: 0012_store_history
Revises: 0011_lost_credentials
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_store_history"
down_revision: str | None = "0011_lost_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE integrations SET backfill_requested = :t "
            "WHERE provider IN ('google_play_console', 'app_store_connect') "
            "AND status IN ('connected', 'error')"
        ),
        {"t": True},
    )


def downgrade() -> None:
    pass
