"""add broadcast_list_labels join table

Lets a label (Label row) be attached to a broadcast audience (BroadcastList).
Mirrors `chat_labels` so the same label palette works on both surfaces — drives
the AudienceInfoPanel + ChatsPanel audience-row "Add to list" flows.

Revision ID: bc_lbl_001
Revises: merge_001
Create Date: 2026-06-13 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_lbl_001"
down_revision: Union[str, None] = "merge_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "broadcast_list_labels",
        sa.Column("broadcast_list_id", sa.String(length=64), nullable=False),
        sa.Column("label_id", sa.String(length=64), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["broadcast_list_id"],
            ["broadcast_lists.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"], ["labels.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("broadcast_list_id", "label_id"),
    )


def downgrade() -> None:
    op.drop_table("broadcast_list_labels")
