"""Add sent_date sent_to sent_cc sent_bcc to transactions

Revision ID: 5f8bfe7b40be
Revises: 9b248243bb26
Create Date: 2026-03-18 16:34:57.732659

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5f8bfe7b40be'
down_revision: Union[str, None] = '9b248243bb26'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('sent_date', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('sent_to', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('sent_cc', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('sent_bcc', sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.drop_column('sent_bcc')
        batch_op.drop_column('sent_cc')
        batch_op.drop_column('sent_to')
        batch_op.drop_column('sent_date')
