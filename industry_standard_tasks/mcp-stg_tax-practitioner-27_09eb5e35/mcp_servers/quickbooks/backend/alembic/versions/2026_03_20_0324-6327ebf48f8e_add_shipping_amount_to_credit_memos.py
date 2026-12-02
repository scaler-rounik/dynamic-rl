"""add shipping_amount to credit_memos

Revision ID: 6327ebf48f8e
Revises: 44b18aab98a3
Create Date: 2026-03-20 03:24:41.761867

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6327ebf48f8e'
down_revision: Union[str, None] = '44b18aab98a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('credit_memos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('shipping_amount', sa.Float(), nullable=False, server_default='0'))


def downgrade() -> None:
    with op.batch_alter_table('credit_memos', schema=None) as batch_op:
        batch_op.drop_column('shipping_amount')
