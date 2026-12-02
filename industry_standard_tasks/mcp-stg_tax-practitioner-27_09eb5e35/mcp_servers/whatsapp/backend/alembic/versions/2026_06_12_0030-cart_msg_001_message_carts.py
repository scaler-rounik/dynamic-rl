"""add message_carts table

Stores per-message snapshots of a "cart sent" bubble — item count, estimated
total, currency, and the JSON line items (so price edits after sending don't
mutate the bubble's display).

Revision ID: cart_msg_001
Revises: mtag_001
Create Date: 2026-06-12 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cart_msg_001"
down_revision: Union[str, None] = "mtag_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "message_carts",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "currency",
            sa.String(length=8),
            nullable=False,
            server_default="INR",
        ),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("message_carts")
