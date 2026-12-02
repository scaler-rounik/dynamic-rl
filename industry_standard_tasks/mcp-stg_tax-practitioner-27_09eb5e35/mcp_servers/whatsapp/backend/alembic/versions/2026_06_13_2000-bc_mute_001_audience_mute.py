"""add muted_until to broadcast_lists

Lets the audience-conv header's "Mute notifications" item persist per-audience
mute state. Mirrors the existing `chats.muted_until` semantics — null = not
muted, far-future timestamp = muted indefinitely.

Revision ID: bc_mute_001
Revises: bc_reply_001
Create Date: 2026-06-13 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_mute_001"
down_revision: Union[str, None] = "bc_reply_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _col_exists(table: str, col: str) -> bool:
    bind = op.get_bind()
    rows = bind.execute(sa.text(f"PRAGMA table_info({table})")).fetchall()
    return any(r[1] == col for r in rows)


def upgrade() -> None:
    if not _col_exists("broadcast_lists", "muted_until"):
        op.add_column(
            "broadcast_lists",
            sa.Column("muted_until", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    if _col_exists("broadcast_lists", "muted_until"):
        op.drop_column("broadcast_lists", "muted_until")
