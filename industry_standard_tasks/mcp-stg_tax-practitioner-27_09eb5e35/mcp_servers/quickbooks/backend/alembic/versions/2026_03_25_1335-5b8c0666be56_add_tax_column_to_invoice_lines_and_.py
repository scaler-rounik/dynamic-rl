"""Add tax column to invoice_lines and credit_memo_lines

Revision ID: 5b8c0666be56
Revises: a896ba79c600
Create Date: 2026-03-25 13:35:10.328734

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5b8c0666be56'
down_revision: Union[str, None] = 'a896ba79c600'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('credit_memo_lines', schema=None) as batch_op:
        batch_op.add_column(sa.Column('tax', sa.Boolean(), server_default=sa.text('0'), nullable=False))

    with op.batch_alter_table('invoice_lines', schema=None) as batch_op:
        batch_op.add_column(sa.Column('tax', sa.Boolean(), server_default=sa.text('0'), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('invoice_lines', schema=None) as batch_op:
        batch_op.drop_column('tax')

    with op.batch_alter_table('credit_memo_lines', schema=None) as batch_op:
        batch_op.drop_column('tax')

