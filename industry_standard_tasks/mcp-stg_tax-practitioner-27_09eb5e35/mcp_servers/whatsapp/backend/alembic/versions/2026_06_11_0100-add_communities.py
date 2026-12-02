"""add communities + community_groups tables

Revision ID: a1c2e3f4d5b6
Revises: merge_heads_001
Create Date: 2026-06-11 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1c2e3f4d5b6"
down_revision: Union[str, Sequence[str], None] = "merge_heads_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "communities",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_user_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("profile_picture_url", sa.String(length=512), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_communities_owner_user_id", "communities", ["owner_user_id"]
    )

    op.create_table(
        "community_groups",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("community_id", sa.String(length=64), nullable=False),
        sa.Column("chat_id", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("profile_picture_url", sa.String(length=512), nullable=True),
        sa.Column("is_announcement", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_member", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("member_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_message_preview", sa.String(length=256), nullable=True),
        sa.Column("last_message_sender_prefix", sa.String(length=64), nullable=True),
        sa.Column("last_activity_at", sa.DateTime(), nullable=True),
        sa.Column("unread_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["community_id"], ["communities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_community_groups_community_id", "community_groups", ["community_id"]
    )
    op.create_index(
        "ix_community_groups_chat_id", "community_groups", ["chat_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_community_groups_chat_id", table_name="community_groups")
    op.drop_index("ix_community_groups_community_id", table_name="community_groups")
    op.drop_table("community_groups")
    op.drop_index("ix_communities_owner_user_id", table_name="communities")
    op.drop_table("communities")
