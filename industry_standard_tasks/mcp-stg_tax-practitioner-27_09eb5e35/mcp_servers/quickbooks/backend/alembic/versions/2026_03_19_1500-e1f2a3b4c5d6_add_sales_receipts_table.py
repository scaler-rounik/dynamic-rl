"""add sales_receipts table

Revision ID: e1f2a3b4c5d6
Revises: b1c2d3e4f5a7
Create Date: 2026-03-19 15:00:00.000000
"""

from typing import Union, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'e1f2a3b4c5d6'
down_revision: Union[str, None] = 'b1c2d3e4f5a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'sales_receipts',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('transaction_id', sa.Integer(), sa.ForeignKey('transactions.id'), nullable=True),
        sa.Column('customer_id', sa.Integer(), sa.ForeignKey('customers.id'), nullable=True),
        sa.Column('customer_name', sa.String(255), nullable=True),
        sa.Column('customer_email', sa.String(255), nullable=True),
        sa.Column('send_later', sa.Boolean(), default=False, nullable=False),
        sa.Column('bill_to', sa.Text(), nullable=True),
        sa.Column('receipt_date', sa.String(20), nullable=False),
        sa.Column('location_of_sale', sa.String(255), nullable=True),
        sa.Column('status', sa.String(50), nullable=False, server_default='Saved'),
        sa.Column('payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('payment_method_name', sa.String(100), nullable=True),
        sa.Column('deposit_to_account_id', sa.Integer(), sa.ForeignKey('accounts.id'), nullable=True),
        sa.Column('deposit_to_account_name', sa.String(255), nullable=True),
        sa.Column('reference_no', sa.String(100), nullable=True),
        sa.Column('subtotal', sa.Float(), default=0.0, nullable=False),
        sa.Column('discount_value', sa.Float(), default=0.0, nullable=False),
        sa.Column('discount_type', sa.String(20), default='percent', nullable=False),
        sa.Column('tax_rate_name', sa.String(100), nullable=True),
        sa.Column('tax_rate_percent', sa.Float(), default=0.0, nullable=False),
        sa.Column('tax_amount', sa.Float(), default=0.0, nullable=False),
        sa.Column('total', sa.Float(), default=0.0, nullable=False),
        sa.Column('amount_received', sa.Float(), default=0.0, nullable=False),
        sa.Column('balance_due', sa.Float(), default=0.0, nullable=False),
        sa.Column('message_on_receipt', sa.Text(), nullable=True),
        sa.Column('message_on_statement', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        'sales_receipt_lines',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('sales_receipt_id', sa.Integer(), sa.ForeignKey('sales_receipts.id'), nullable=False),
        sa.Column('line_number', sa.Integer(), default=1, nullable=False),
        sa.Column('item_id', sa.Integer(), sa.ForeignKey('items.id'), nullable=True),
        sa.Column('item_name', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('quantity', sa.Float(), default=0.0, nullable=False),
        sa.Column('unit_price', sa.Float(), default=0.0, nullable=False),
        sa.Column('amount', sa.Float(), default=0.0, nullable=False),
        sa.Column('tax', sa.Boolean(), default=False, nullable=False),
    )


def downgrade() -> None:
    op.drop_table('sales_receipt_lines')
    op.drop_table('sales_receipts')
