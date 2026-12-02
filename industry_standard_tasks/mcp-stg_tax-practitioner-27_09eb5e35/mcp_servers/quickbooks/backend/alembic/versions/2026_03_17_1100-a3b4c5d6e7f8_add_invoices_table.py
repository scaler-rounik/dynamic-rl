"""add invoices and invoice_lines tables

Revision ID: a3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-03-17 11:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, None] = "f2a3b4c5d6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("transaction_id", sa.Integer, sa.ForeignKey("transactions.id"), nullable=True),
        # Customer
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=True),
        sa.Column("customer_name", sa.String(255), nullable=True),
        sa.Column("customer_email", sa.String(255), nullable=True),
        sa.Column("bill_to", sa.Text, nullable=True),
        sa.Column("ship_to", sa.Text, nullable=True),
        sa.Column("ship_via", sa.String(100), nullable=True),
        sa.Column("shipping_date", sa.String(20), nullable=True),
        sa.Column("tracking_no", sa.String(100), nullable=True),
        # Invoice details
        sa.Column("invoice_number", sa.String(50), nullable=True),
        sa.Column("terms", sa.String(50), nullable=True),
        sa.Column("invoice_date", sa.String(20), nullable=False),
        sa.Column("due_date", sa.String(20), nullable=False),
        sa.Column("status", sa.String(50), nullable=False, server_default="Draft"),
        # Financials
        sa.Column("subtotal", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("discount_value", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("discount_type", sa.String(20), nullable=False, server_default="percent"),
        sa.Column("tax_rate_name", sa.String(100), nullable=True),
        sa.Column("tax_rate_percent", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("tax_amount", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("tax_manual_override", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("tax_manual_rate", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("tax_manual_amount", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("tax_manual_reason", sa.String(255), nullable=True),
        sa.Column("shipping_amount", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("total", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("deposit_amount", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("deposit_payment_method", sa.String(100), nullable=True),
        sa.Column("deposit_reference_no", sa.String(100), nullable=True),
        sa.Column("deposit_to_account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=True),
        sa.Column("deposit_to_account_name", sa.String(255), nullable=True),
        sa.Column("balance_due", sa.Float, nullable=False, server_default=sa.text("0.0")),
        # Notes
        sa.Column("note_to_customer", sa.Text, nullable=True),
        sa.Column("internal_notes", sa.Text, nullable=True),
        sa.Column("memo_on_statement", sa.Text, nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "invoice_lines",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("invoice_id", sa.Integer, sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column("line_number", sa.Integer, nullable=False, server_default=sa.text("1")),
        sa.Column("line_type", sa.String(20), nullable=False, server_default="item"),
        sa.Column("item_id", sa.Integer, sa.ForeignKey("items.id"), nullable=True),
        sa.Column("item_name", sa.String(255), nullable=True),
        sa.Column("sku", sa.String(100), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("quantity", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("unit_price", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("amount", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("text", sa.Text, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("invoice_lines")
    op.drop_table("invoices")
