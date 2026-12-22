"""Application store ids and creator, integration backfill flag.

* ``applications.store_ids`` / ``applications.created_by``: match the same app across providers
  (AdMob ↔ App Store / Google Play) and tell synced applications from the ones users added.
  Existing applications that a sync created (category "Uncategorized" with a provider link)
  get the provider of their first link.
* ``app_user_days``: days on which an app user was active, for daily active users. Filled from
  existing events and each user's first and last seen day.
* ``integrations.backfill_requested``: the next sync re-reads the full backfill window. Set for
  Google Play, whose subscription charges were stored as one-time purchases and which now
  derives subscriber counts from them.

Revision ID: 0007_app_identity
Revises: 0006_tracked_links
Create Date: 2026-12-16
"""

from collections.abc import Sequence
from datetime import date

import sqlalchemy as sa
from alembic import op

revision: str = "0007_app_identity"
down_revision: str | None = "0006_tracked_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("store_ids", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("created_by", sa.String(length=40), nullable=True))
    with op.batch_alter_table("integrations", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("backfill_requested", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    op.create_table(
        "app_user_days",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("app_user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["app_user_id"], ["app_users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("app_user_id", "day"),
    )
    with op.batch_alter_table("app_user_days", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_app_user_days_workspace_id"), ["workspace_id"], unique=False)
        batch_op.create_index("ix_app_user_days_app_day", ["application_id", "day"], unique=False)

    conn = op.get_bind()
    seen_days: set[tuple[int, str]] = set()
    rows = []
    for q in (
        "SELECT id, workspace_id, application_id, first_seen_at FROM app_users",
        "SELECT id, workspace_id, application_id, last_seen_at FROM app_users",
        "SELECT DISTINCT u.id, u.workspace_id, u.application_id, e.occurred_at FROM app_events e "
        "JOIN app_users u ON u.id = e.app_user_id",
    ):
        for uid, ws, app, ts in conn.execute(sa.text(q)).all():
            if ts is None:
                continue
            day = str(ts)[:10]
            if (uid, day) in seen_days:
                continue
            seen_days.add((uid, day))
            rows.append({"workspace_id": ws, "application_id": app, "app_user_id": uid, "day": day})
    if rows:
        table = sa.table(
            "app_user_days",
            sa.column("workspace_id", sa.Integer),
            sa.column("application_id", sa.Integer),
            sa.column("app_user_id", sa.Integer),
            sa.column("day", sa.Date),
        )
        for r in rows:
            r["day"] = date.fromisoformat(r["day"])
        op.bulk_insert(table, rows)

    rows = conn.execute(
        sa.text(
            "SELECT a.id, i.provider FROM applications a "
            "JOIN app_links l ON l.application_id = a.id "
            "JOIN integrations i ON i.id = l.integration_id "
            "WHERE a.is_demo = :f AND a.category = 'Uncategorized' "
            "ORDER BY l.id"
        ),
        {"f": False},
    ).all()
    seen: set[int] = set()
    for app_id, provider in rows:
        if app_id in seen:
            continue
        seen.add(app_id)
        conn.execute(
            sa.text("UPDATE applications SET created_by = :p WHERE id = :id"), {"p": provider, "id": app_id}
        )
    conn.execute(
        sa.text(
            "UPDATE integrations SET backfill_requested = :t "
            "WHERE provider IN ('google_play_console', 'admob') AND status IN ('connected', 'error')"
        ),
        {"t": True},
    )


def downgrade() -> None:
    op.drop_table("app_user_days")
    with op.batch_alter_table("integrations", schema=None) as batch_op:
        batch_op.drop_column("backfill_requested")
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_column("created_by")
        batch_op.drop_column("store_ids")
