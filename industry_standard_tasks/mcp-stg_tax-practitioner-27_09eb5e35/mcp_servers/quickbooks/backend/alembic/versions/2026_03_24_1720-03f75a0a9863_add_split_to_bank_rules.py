"""add_split_to_bank_rules

Revision ID: 03f75a0a9863
Revises: f3a0fc595d6b
Create Date: 2026-03-24 17:20:18.960198

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '03f75a0a9863'
down_revision: Union[str, None] = 'f3a0fc595d6b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bank_rules', schema=None) as batch_op:
        batch_op.add_column(sa.Column('split_by', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('split_lines', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('bank_rules', schema=None) as batch_op:
        batch_op.drop_column('split_lines')
        batch_op.drop_column('split_by')
