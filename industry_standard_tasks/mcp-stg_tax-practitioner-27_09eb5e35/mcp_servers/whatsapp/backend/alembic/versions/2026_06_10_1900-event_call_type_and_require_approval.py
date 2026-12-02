"""add call_type + require_approval to message_events

Revision ID: f3b8d025c47a
Revises: e2a7c91f4b03
Create Date: 2026-06-10 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f3b8d025c47a"
down_revision: Union[str, Sequence[str], None] = "e2a7c91f4b03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite can't ALTER ADD COLUMN with NOT NULL + no default in one step,
    # so we add nullable with a server_default and rely on application code
    # to populate going forward.
    op.add_column(
        "message_events",
        sa.Column("call_type", sa.String(length=8), nullable=True),
    )
    op.add_column(
        "message_events",
        sa.Column(
            "require_approval",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("message_events", "require_approval")
    op.drop_column("message_events", "call_type")
