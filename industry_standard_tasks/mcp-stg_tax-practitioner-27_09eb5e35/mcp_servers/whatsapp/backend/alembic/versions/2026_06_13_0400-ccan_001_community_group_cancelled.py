"""add is_cancelled flag to community_groups

Withdrawing a pending group suggestion keeps the row but marks it cancelled
(rendered as a "Cancelled" badge in Pending groups) rather than deleting it.

Revision ID: ccan_001
Revises: csug_001
Create Date: 2026-06-13 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ccan_001"
down_revision: Union[str, None] = "csug_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "community_groups",
        sa.Column(
            "is_cancelled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("community_groups", "is_cancelled")
