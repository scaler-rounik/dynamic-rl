"""add reported_at to messages

Adds a nullable timestamp column to ``messages`` so the per-message kebab's
"Report" action can flip a persistent flag (NULL = not reported, datetime =
reported at that moment). Idempotent on the endpoint — re-reporting a
message is a no-op rather than re-stamping.

Revision ID: msg_rep_001
Revises: bc_star_001
Create Date: 2026-06-13 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "msg_rep_001"
down_revision: Union[str, None] = "bc_star_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("reported_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("messages", "reported_at")
