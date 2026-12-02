"""add next_room_ordinal to breakout_sessions

Revision ID: add_breakout_next_room_ordinal_001
Revises: add_meeting_host_tools_001
Create Date: 2026-05-08 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_breakout_next_room_ordinal_001"
down_revision: Union[str, None] = "add_meeting_host_tools_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "breakout_sessions",
        sa.Column(
            "next_room_ordinal",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    # Backfill: bring existing sessions up to one past their highest live room.
    op.execute(
        """
        UPDATE breakout_sessions
        SET next_room_ordinal = COALESCE(
            (SELECT MAX(display_order) FROM breakout_rooms
             WHERE breakout_rooms.session_id = breakout_sessions.id),
            0
        ) + 1
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("breakout_sessions") as batch_op:
        batch_op.drop_column("next_room_ordinal")
