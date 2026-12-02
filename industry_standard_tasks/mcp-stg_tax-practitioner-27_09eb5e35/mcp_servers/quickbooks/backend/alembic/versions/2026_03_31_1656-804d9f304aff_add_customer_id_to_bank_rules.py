"""Add customer_id to bank_rules

Revision ID: 804d9f304aff
Revises: 9fc51b47c5ab
Create Date: 2026-03-31 16:56:31.202262

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '804d9f304aff'
down_revision: Union[str, None] = '9fc51b47c5ab'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bank_rules', schema=None) as batch_op:
        batch_op.add_column(sa.Column('customer_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('bank_rules', schema=None) as batch_op:
        batch_op.drop_column('customer_id')
