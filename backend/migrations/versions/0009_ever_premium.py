"""Remember that an app user has been Pro, for the "never Pro" push audience.

Revision ID: 0009_ever_premium
Revises: 0008_app_actions
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_ever_premium"
down_revision: str | None = "0008_app_actions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("app_users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("ever_premium", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    # Everyone who is or was recorded with a Pro source has been Pro.
    op.execute(
        sa.text(
            "UPDATE app_users SET ever_premium = :t WHERE premium = :t OR premium_source != ''"
        ).bindparams(t=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("app_users", schema=None) as batch_op:
        batch_op.drop_column("ever_premium")
