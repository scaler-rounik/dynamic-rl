"""add metrics_synced flag to broadcasts

Adds ``metrics_synced`` (boolean) and ``metrics_synced_at`` (datetime) columns
to ``broadcasts`` so the broadcast-details drawer's Performance section can
expand its Delivered / Read rate / Reply rate rows once the user has pressed
Refresh — and keep them visible across reloads.

Revision ID: bc_metrics_001
Revises: rep_001
Create Date: 2026-06-13 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_metrics_001"
down_revision: Union[str, None] = "rep_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "broadcasts",
        sa.Column(
            "metrics_synced",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "broadcasts",
        sa.Column("metrics_synced_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("broadcasts", "metrics_synced_at")
    op.drop_column("broadcasts", "metrics_synced")
