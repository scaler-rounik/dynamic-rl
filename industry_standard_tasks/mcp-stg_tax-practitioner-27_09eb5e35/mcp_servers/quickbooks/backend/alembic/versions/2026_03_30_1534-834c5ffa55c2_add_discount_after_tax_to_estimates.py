"""add discount_after_tax to estimates

Revision ID: 834c5ffa55c2
Revises: 9fc51b47c5ab
Create Date: 2026-03-30 15:34:51.744106

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '834c5ffa55c2'
down_revision: Union[str, None] = '9fc51b47c5ab'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('estimates', schema=None) as batch_op:
        batch_op.add_column(sa.Column('discount_after_tax', sa.Boolean(), nullable=False, server_default=sa.text('0')))


def downgrade() -> None:
    with op.batch_alter_table('estimates', schema=None) as batch_op:
        batch_op.drop_column('discount_after_tax')
