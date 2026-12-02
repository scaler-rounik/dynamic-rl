"""add_refund_receipts_table

Revision ID: aa23feda52ce
Revises: dfad0a9bfd7c
Create Date: 2026-03-20 14:39:42.319725

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'aa23feda52ce'
down_revision: Union[str, None] = 'dfad0a9bfd7c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'refund_receipts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('transaction_id', sa.Integer(), nullable=True),
        sa.Column('customer_id', sa.Integer(), nullable=True),
        sa.Column('customer_name', sa.String(length=255), nullable=True),
        sa.Column('customer_email', sa.String(length=255), nullable=True),
        sa.Column('bill_to', sa.Text(), nullable=True),
        sa.Column('refund_receipt_number', sa.String(length=50), nullable=True),
        sa.Column('refund_receipt_date', sa.String(length=20), nullable=False),
        sa.Column('location_of_sale', sa.String(length=255), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('payment_method_id', sa.Integer(), nullable=True),
        sa.Column('payment_method_name', sa.String(length=100), nullable=True),
        sa.Column('refund_from_account_id', sa.Integer(), nullable=True),
        sa.Column('refund_from_account_name', sa.String(length=255), nullable=True),
        sa.Column('check_no', sa.String(length=50), nullable=True),
        sa.Column('print_later', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('discount_value', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('discount_type', sa.String(length=20), nullable=False),
        sa.Column('tax_rate_name', sa.String(length=100), nullable=True),
        sa.Column('tax_rate_percent', sa.Float(), nullable=False),
        sa.Column('tax_amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('total', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('balance_due', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('note_to_customer', sa.Text(), nullable=True),
        sa.Column('memo_on_statement', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id']),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id']),
        sa.ForeignKeyConstraint(['payment_method_id'], ['payment_methods.id']),
        sa.ForeignKeyConstraint(['refund_from_account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('company_id', 'refund_receipt_number', name='uq_refund_receipts_company_rr_number'),
    )
    op.create_table(
        'refund_receipt_lines',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('refund_receipt_id', sa.Integer(), nullable=False),
        sa.Column('line_number', sa.Integer(), nullable=False),
        sa.Column('line_type', sa.String(length=20), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=True),
        sa.Column('item_name', sa.String(length=255), nullable=True),
        sa.Column('sku', sa.String(length=100), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('unit_price', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('tax', sa.Boolean(), nullable=False, server_default='0'),
        sa.ForeignKeyConstraint(['item_id'], ['items.id']),
        sa.ForeignKeyConstraint(['refund_receipt_id'], ['refund_receipts.id']),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('refund_receipt_lines')
    op.drop_table('refund_receipts')
