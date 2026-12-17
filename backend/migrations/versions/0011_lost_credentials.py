"""Flag live integrations whose stored keys were lost.

On SQLite, earlier startups ran migrations with foreign keys on, and batch table rebuilds of
``integrations`` cascade-deleted its app links, stored credentials and sync runs (fixed in
app.migrate). Such integrations still read "connected" but can no longer sync, and the
scheduler skips them silently. Mark them as failing so the Integrations page asks to reconnect;
reconnecting stores the keys again and the next sync re-creates the app links.

Revision ID: 0011_lost_credentials
Revises: 0010_google_play_subscriptions
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_lost_credentials"
down_revision: str | None = "0010_google_play_subscriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MESSAGE = "The stored keys for this integration were lost in a server update. Reconnect it to resume syncing."


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE integrations SET status = 'error', last_error = :m "
            "WHERE status IN ('connected', 'error') "
            "AND id NOT IN (SELECT integration_id FROM integration_credentials)"
        ),
        {"m": MESSAGE},
    )


def downgrade() -> None:
    pass
