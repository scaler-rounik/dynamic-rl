"""add is_cancelled to message_events

Revision ID: 9c4e6a87f2db
Revises: f3b8d025c47a
Create Date: 2026-06-10 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c4e6a87f2db"
down_revision: Union[str, Sequence[str], None] = "f3b8d025c47a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "message_events",
        sa.Column(
            "is_cancelled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("message_events", "is_cancelled")
