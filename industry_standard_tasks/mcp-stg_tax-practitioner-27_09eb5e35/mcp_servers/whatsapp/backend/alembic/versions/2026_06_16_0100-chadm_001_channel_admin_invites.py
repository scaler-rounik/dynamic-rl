"""create channel_admin_invites table

Records channel-admin invitations (owner → contact). Surfaces in the "N invited"
section of Channel info, where each pending invite can be revoked.

Revision ID: chadm_001
Revises: ccan_001
Create Date: 2026-06-16 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "chadm_001"
down_revision: Union[str, None] = "ccan_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "channel_admin_invites",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("chat_id", sa.String(length=64), nullable=False),
        sa.Column("contact_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="invited"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_id", "contact_id", name="uq_chan_admin_invite"),
    )
    op.create_index(
        "ix_channel_admin_invites_chat_id", "channel_admin_invites", ["chat_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_channel_admin_invites_chat_id", table_name="channel_admin_invites")
    op.drop_table("channel_admin_invites")
