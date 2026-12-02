"""add estimates table

Revision ID: b4c5d6e7f8a9
Revises: a3f7d9e1b2c4
Create Date: 2026-03-17 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b4c5d6e7f8a9"
down_revision: Union[str, None] = "d66c7c74854c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "estimates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        # Customer
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("customer_name", sa.String(255), nullable=True),
        sa.Column("customer_email", sa.String(255), nullable=True),
        sa.Column("bill_to", sa.Text(), nullable=True),
        sa.Column("ship_to", sa.Text(), nullable=True),
        sa.Column("ship_via", sa.String(100), nullable=True),
        sa.Column("shipping_date", sa.String(20), nullable=True),
        sa.Column("tracking_no", sa.String(100), nullable=True),
        # Estimate details
        sa.Column("estimate_number", sa.String(50), nullable=True),
        sa.Column("terms", sa.String(50), nullable=True),
        sa.Column("estimate_date", sa.String(20), nullable=False),
        sa.Column("expiration_date", sa.String(20), nullable=False),
        sa.Column("status", sa.String(50), nullable=False, server_default="Pending"),
        sa.Column("accepted_by", sa.String(255), nullable=True),
        sa.Column("accepted_date", sa.String(20), nullable=True),
        # Financials
        sa.Column("subtotal", sa.Float(), nullable=False, server_default="0"),
        sa.Column("discount_value", sa.Float(), nullable=False, server_default="0"),
        sa.Column("discount_type", sa.String(20), nullable=False, server_default="percent"),
        sa.Column("tax_rate_name", sa.String(100), nullable=True),
        sa.Column("tax_rate_percent", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tax_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tax_manual_override", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("tax_manual_rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tax_manual_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tax_manual_reason", sa.String(255), nullable=True),
        sa.Column("shipping_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("total", sa.Float(), nullable=False, server_default="0"),
        # Notes
        sa.Column("note_to_customer", sa.Text(), nullable=True),
        sa.Column("internal_notes", sa.Text(), nullable=True),
        sa.Column("memo_on_statement", sa.Text(), nullable=True),
        sa.Column("payment_instructions", sa.Text(), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        # Keys
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
    )

    op.create_table(
        "estimate_lines",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("estimate_id", sa.Integer(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("line_type", sa.String(20), nullable=False, server_default="item"),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("item_name", sa.String(255), nullable=True),
        sa.Column("sku", sa.String(100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("unit_price", sa.Float(), nullable=False, server_default="0"),
        sa.Column("amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("text", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["estimate_id"], ["estimates.id"]),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"]),
    )


def downgrade() -> None:
    op.drop_table("estimate_lines")
    op.drop_table("estimates")
