"""add receipt_number to sales_receipts

Revision ID: 8a77b4e4666b
Revises: 0bf7f81a3694
Create Date: 2026-03-24 13:29:29.070941

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8a77b4e4666b'
down_revision: Union[str, None] = '0bf7f81a3694'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('sales_receipts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('receipt_number', sa.String(length=50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('sales_receipts', schema=None) as batch_op:
        batch_op.drop_column('receipt_number')
