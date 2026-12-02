"""Add discount_after_tax and tax_amount_manual to refund_receipts

Revision ID: 4b0685e1c7f3
Revises: 08d06d87e18e
Create Date: 2026-03-23 13:36:43.727968

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4b0685e1c7f3'
down_revision: Union[str, None] = '08d06d87e18e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('refund_receipts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('discount_after_tax', sa.Boolean(), server_default=sa.text('0'), nullable=False))
        batch_op.add_column(sa.Column('tax_amount_manual', sa.String(length=50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('refund_receipts', schema=None) as batch_op:
        batch_op.drop_column('tax_amount_manual')
        batch_op.drop_column('discount_after_tax')
