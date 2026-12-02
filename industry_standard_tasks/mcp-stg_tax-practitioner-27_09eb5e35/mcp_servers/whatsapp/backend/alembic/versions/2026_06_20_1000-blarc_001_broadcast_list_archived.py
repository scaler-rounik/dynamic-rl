"""add archived column to broadcast_lists

The chats-sidebar audience-row kebab already exposes "Archive chat" via the
audience variant of ChatRowMenu, but BroadcastList had no archive state —
clicking the row sent POST /chats/broadcast:<id>/archive (404) and silently
left the row in the main list. This column gives audiences the same
archive lifecycle as Chats.

Revision ID: blarc_001
Revises: 2cd1c2d81c43
Create Date: 2026-06-20 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "blarc_001"
down_revision: Union[str, None] = "2cd1c2d81c43"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "broadcast_lists",
        sa.Column(
            "archived",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("broadcast_lists", "archived")
