"""add_delivery_method_to_transactions

Revision ID: c9f8e7d6b5a4
Revises: 75aa6507af04
Create Date: 2026-03-12 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c9f8e7d6b5a4'
down_revision: Union[str, None] = '75aa6507af04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('delivery_method', sa.String(length=50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.drop_column('delivery_method')
