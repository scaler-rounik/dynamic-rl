"""add missing columns to recurring_transactions

Revision ID: 1d9d47e09b21
Revises: 5b8c0666be56
Create Date: 2026-03-25 14:40:26.624206

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1d9d47e09b21'
down_revision: Union[str, None] = '5b8c0666be56'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('recurring_transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('customer_vendor_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('terms', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('memo', sa.String(length=1000), nullable=True))
        batch_op.add_column(sa.Column('mailing_address', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('category', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('description', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('doc_number', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('due_date', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('bank_account', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('lines_json', sa.String(length=10000), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('recurring_transactions', schema=None) as batch_op:
        batch_op.drop_column('lines_json')
        batch_op.drop_column('bank_account')
        batch_op.drop_column('due_date')
        batch_op.drop_column('doc_number')
        batch_op.drop_column('description')
        batch_op.drop_column('category')
        batch_op.drop_column('mailing_address')
        batch_op.drop_column('memo')
        batch_op.drop_column('terms')
        batch_op.drop_column('customer_vendor_id')

