"""add community_members table + communities.created_by_name

Revision ID: c8f2a1b3d4e5
Revises: c7e1a9d4f3b2
Create Date: 2026-06-11 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8f2a1b3d4e5"
down_revision: Union[str, Sequence[str], None] = "c7e1a9d4f3b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("communities") as batch:
        batch.add_column(sa.Column("created_by_name", sa.String(length=128), nullable=True))

    op.create_table(
        "community_members",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("community_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=True),
        sa.Column("about", sa.String(length=256), nullable=True),
        sa.Column("profile_picture_url", sa.String(length=512), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False, server_default=sa.text("'member'")),
        sa.Column("is_self", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["community_id"], ["communities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_community_members_community_id", "community_members", ["community_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_community_members_community_id", table_name="community_members")
    op.drop_table("community_members")
    with op.batch_alter_table("communities") as batch:
        batch.drop_column("created_by_name")
