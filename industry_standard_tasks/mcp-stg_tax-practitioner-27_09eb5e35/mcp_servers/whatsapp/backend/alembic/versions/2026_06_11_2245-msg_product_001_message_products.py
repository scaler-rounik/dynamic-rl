"""message_products: per-message catalogue-item attachment

Revision ID: msg_product_001
Revises: e17d67c709f4
Create Date: 2026-06-11 22:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "msg_product_001"
down_revision: Union[str, None] = "e17d67c709f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "message_products",
        sa.Column("message_id", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("message_id"),
    )
    op.create_index(
        "ix_message_products_product_id",
        "message_products",
        ["product_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_message_products_product_id", table_name="message_products")
    op.drop_table("message_products")
