"""add forwarded-from-channel snapshot columns to messages

When a channel post is forwarded into another channel, the copy snapshots the
source channel's id + name so the target feed can render "Forwarded · {name}"
with a "View channel" CTA back to the origin channel.

Revision ID: fwdch_001
Revises: msr_001
Create Date: 2026-06-17 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "fwdch_001"
down_revision: Union[str, None] = "msr_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("forwarded_from_chat_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "messages",
        sa.Column("forwarded_from_name", sa.String(length=128), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("messages", "forwarded_from_name")
    op.drop_column("messages", "forwarded_from_chat_id")
