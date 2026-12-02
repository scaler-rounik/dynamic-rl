"""add_post_method_to_bank_transactions

Revision ID: 419ba50a5d42
Revises: 5b8c0666be56
Create Date: 2026-03-25 23:16:10.187420

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '419ba50a5d42'
down_revision: Union[str, None] = '5b8c0666be56'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bank_transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('post_method', sa.String(length=30), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('bank_transactions', schema=None) as batch_op:
        batch_op.drop_column('post_method')
