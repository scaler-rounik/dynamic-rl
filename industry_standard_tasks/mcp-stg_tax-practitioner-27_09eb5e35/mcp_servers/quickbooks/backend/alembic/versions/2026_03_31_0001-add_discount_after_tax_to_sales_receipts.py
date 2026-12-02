"""add discount_after_tax to sales_receipts

Revision ID: c0b832c4b983
Revises: 834c5ffa55c2
Create Date: 2026-03-31 00:01:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c0b832c4b983'
down_revision: Union[str, None] = '834c5ffa55c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('sales_receipts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('discount_after_tax', sa.Boolean(), nullable=False, server_default=sa.text('0')))


def downgrade() -> None:
    with op.batch_alter_table('sales_receipts', schema=None) as batch_op:
        batch_op.drop_column('discount_after_tax')
