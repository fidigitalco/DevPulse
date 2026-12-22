"""App actions (block, delete, grant Pro, notify from DevPulse) and who deleted an account.

Revision ID: 0008_app_actions
Revises: 0007_app_identity
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_app_actions"
down_revision: str | None = "0007_app_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("actions_url", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("actions_secret", sa.Text(), nullable=True))
    with op.batch_alter_table("app_users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("blocked", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(
            sa.Column("delete_source", sa.String(length=16), nullable=False, server_default="")
        )
        batch_op.add_column(sa.Column("delete_via", sa.String(length=16), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("deleted_by", sa.String(length=160), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("app_users", schema=None) as batch_op:
        batch_op.drop_column("deleted_by")
        batch_op.drop_column("delete_via")
        batch_op.drop_column("delete_source")
        batch_op.drop_column("blocked")
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_column("actions_secret")
        batch_op.drop_column("actions_url")
