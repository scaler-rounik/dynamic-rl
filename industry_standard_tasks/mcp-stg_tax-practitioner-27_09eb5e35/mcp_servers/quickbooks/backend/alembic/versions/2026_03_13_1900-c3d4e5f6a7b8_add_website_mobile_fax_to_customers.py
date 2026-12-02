"""add_website_mobile_fax_to_customers

Revision ID: c3d4e5f6a7b8
Revises: f2c1b0a9e8d7
Create Date: 2026-03-13 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'f2c1b0a9e8d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('customers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('website', sa.String(255), nullable=True))
        batch_op.add_column(sa.Column('mobile', sa.String(50), nullable=True))
        batch_op.add_column(sa.Column('fax', sa.String(50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('customers', schema=None) as batch_op:
        batch_op.drop_column('fax')
        batch_op.drop_column('mobile')
        batch_op.drop_column('website')
