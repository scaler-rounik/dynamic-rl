"""add_action_mode_to_bank_rules

Revision ID: a896ba79c600
Revises: 03f75a0a9863
Create Date: 2026-03-24 20:23:43.234178

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a896ba79c600'
down_revision: Union[str, None] = '03f75a0a9863'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bank_rules', schema=None) as batch_op:
        batch_op.add_column(sa.Column('action_mode', sa.String(length=10), nullable=False, server_default='assign'))


def downgrade() -> None:
    with op.batch_alter_table('bank_rules', schema=None) as batch_op:
        batch_op.drop_column('action_mode')
