"""Add location_of_sale to credit_memos

Revision ID: 08d06d87e18e
Revises: aa23feda52ce
Create Date: 2026-03-23 13:24:21.145782

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '08d06d87e18e'
down_revision: Union[str, None] = 'aa23feda52ce'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('credit_memos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('location_of_sale', sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('credit_memos', schema=None) as batch_op:
        batch_op.drop_column('location_of_sale')
