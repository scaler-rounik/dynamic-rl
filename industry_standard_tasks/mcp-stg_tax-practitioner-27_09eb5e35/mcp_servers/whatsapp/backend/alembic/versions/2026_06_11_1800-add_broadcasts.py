"""add broadcasts table (sent broadcast campaigns)

Revision ID: add_broadcasts_001
Revises: add_channel_directory_001
Create Date: 2026-06-11 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_broadcasts_001"
down_revision: Union[str, Sequence[str], None] = "add_channel_directory_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Campaign history — one row per "Create broadcast" send. audience_name +
    # recipient_count are snapshotted so the row survives audience edits/deletes.
    op.create_table(
        "broadcasts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("owner_user_id", sa.String(length=64), nullable=False),
        sa.Column("broadcast_list_id", sa.String(length=64), nullable=True),
        sa.Column("audience_name", sa.String(length=100), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("button_json", sa.JSON(), nullable=True),
        sa.Column("recipient_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("estimated_cost", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "sent_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["broadcast_list_id"], ["broadcast_lists.id"], ondelete="SET NULL"
        ),
    )
    op.create_index("ix_broadcasts_owner_user_id", "broadcasts", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_broadcasts_owner_user_id", table_name="broadcasts")
    op.drop_table("broadcasts")
