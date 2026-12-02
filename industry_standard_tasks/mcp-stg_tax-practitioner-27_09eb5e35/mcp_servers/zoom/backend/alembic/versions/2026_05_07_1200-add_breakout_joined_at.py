"""add joined_at to breakout_room_assignments

Revision ID: add_breakout_joined_at_001
Revises: add_breakout_rooms_001
Create Date: 2026-05-07 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_breakout_joined_at_001"
down_revision: Union[str, None] = "add_breakout_rooms_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "breakout_room_assignments",
        sa.Column("joined_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("breakout_room_assignments", "joined_at")
