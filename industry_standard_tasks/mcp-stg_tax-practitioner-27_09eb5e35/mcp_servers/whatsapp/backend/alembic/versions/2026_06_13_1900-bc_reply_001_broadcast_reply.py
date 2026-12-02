"""add reply_to_broadcast_id to broadcasts + broadcast_id to messages

Lets a broadcast quote-reply another broadcast (clicking the custom_reply
button on an audience-conv bubble fires a new broadcast that quotes the
original). ``messages.broadcast_id`` ties each per-recipient broadcast
message back to its campaign so the reply's ``reply_to_message_id`` can be
resolved per-chat.

Revision ID: bc_reply_001
Revises: 530d315d94ae
Create Date: 2026-06-13 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_reply_001"
down_revision: Union[str, None] = "530d315d94ae"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _col_exists(table: str, col: str) -> bool:
    bind = op.get_bind()
    rows = bind.execute(sa.text(f"PRAGMA table_info({table})")).fetchall()
    return any(r[1] == col for r in rows)


def upgrade() -> None:
    # Idempotent — SQLAlchemy may auto-create the broadcasts column in dev
    # environments where ``Base.metadata.create_all`` ran ahead of Alembic.
    if not _col_exists("broadcasts", "reply_to_broadcast_id"):
        op.add_column(
            "broadcasts",
            sa.Column("reply_to_broadcast_id", sa.String(length=64), nullable=True),
        )
    if not _col_exists("messages", "broadcast_id"):
        op.add_column(
            "messages",
            sa.Column("broadcast_id", sa.String(length=64), nullable=True),
        )
        op.create_index(
            "ix_messages_broadcast_id",
            "messages",
            ["broadcast_id"],
        )


def downgrade() -> None:
    if _col_exists("messages", "broadcast_id"):
        op.drop_index("ix_messages_broadcast_id", table_name="messages")
        op.drop_column("messages", "broadcast_id")
    if _col_exists("broadcasts", "reply_to_broadcast_id"):
        op.drop_column("broadcasts", "reply_to_broadcast_id")
