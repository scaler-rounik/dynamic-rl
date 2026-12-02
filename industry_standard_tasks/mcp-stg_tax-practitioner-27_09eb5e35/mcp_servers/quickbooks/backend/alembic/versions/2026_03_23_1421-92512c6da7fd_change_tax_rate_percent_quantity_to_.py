"""Change tax_rate_percent quantity to Numeric and tax_amount_manual to Numeric in refund_receipts

Revision ID: 92512c6da7fd
Revises: 4b0685e1c7f3
Create Date: 2026-03-23 14:21:23.592959

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '92512c6da7fd'
down_revision: Union[str, None] = '4b0685e1c7f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('refund_receipt_lines', schema=None) as batch_op:
        batch_op.alter_column('quantity',
               existing_type=sa.FLOAT(),
               type_=sa.Numeric(precision=12, scale=2),
               existing_nullable=False)

    with op.batch_alter_table('refund_receipts', schema=None) as batch_op:
        batch_op.alter_column('tax_rate_percent',
               existing_type=sa.FLOAT(),
               type_=sa.Numeric(precision=5, scale=2),
               existing_nullable=False)
        batch_op.alter_column('tax_amount_manual',
               existing_type=sa.VARCHAR(length=50),
               type_=sa.Numeric(precision=12, scale=2),
               existing_nullable=True)


def downgrade() -> None:
    with op.batch_alter_table('refund_receipts', schema=None) as batch_op:
        batch_op.alter_column('tax_amount_manual',
               existing_type=sa.Numeric(precision=12, scale=2),
               type_=sa.VARCHAR(length=50),
               existing_nullable=True)
        batch_op.alter_column('tax_rate_percent',
               existing_type=sa.Numeric(precision=5, scale=2),
               type_=sa.FLOAT(),
               existing_nullable=False)

    with op.batch_alter_table('refund_receipt_lines', schema=None) as batch_op:
        batch_op.alter_column('quantity',
               existing_type=sa.Numeric(precision=12, scale=2),
               type_=sa.FLOAT(),
               existing_nullable=False)
