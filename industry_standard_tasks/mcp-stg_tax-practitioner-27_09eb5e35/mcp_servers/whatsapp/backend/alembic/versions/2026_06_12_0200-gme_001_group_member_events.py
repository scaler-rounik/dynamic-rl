"""add group_member_events table

Audit log for "View member changes" — captures additions, removals, and
self-exits with a frozen snapshot of the affected person's name and avatar
so the drawer can render entries even after the underlying group_members
row is deleted.

Revision ID: gme_001
Revises: merge_bc_cart_001
Create Date: 2026-06-12 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "gme_001"
down_revision: Union[str, None] = "merge_bc_cart_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_member_events",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("chat_id", sa.String(length=64), nullable=False),
        sa.Column("user_jid", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("name_snapshot", sa.String(length=128), nullable=True),
        sa.Column("photo_snapshot", sa.String(length=512), nullable=True),
        sa.Column(
            "happened_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["chat_id"], ["chats.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_group_member_events_chat_id",
        "group_member_events",
        ["chat_id"],
    )
    op.create_index(
        "ix_group_member_events_user_jid",
        "group_member_events",
        ["user_jid"],
    )


def downgrade() -> None:
    op.drop_index("ix_group_member_events_user_jid", table_name="group_member_events")
    op.drop_index("ix_group_member_events_chat_id", table_name="group_member_events")
    op.drop_table("group_member_events")
