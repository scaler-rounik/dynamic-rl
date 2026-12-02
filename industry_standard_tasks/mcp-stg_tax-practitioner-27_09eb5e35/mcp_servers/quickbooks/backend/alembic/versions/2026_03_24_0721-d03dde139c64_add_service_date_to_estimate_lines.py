"""Add service_date to estimate_lines

Revision ID: d03dde139c64
Revises: 7629ef3ad125
Create Date: 2026-03-24 07:21:26.940473

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd03dde139c64'
down_revision: Union[str, None] = '7629ef3ad125'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('estimate_lines', schema=None) as batch_op:
        batch_op.add_column(sa.Column('service_date', sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('estimate_lines', schema=None) as batch_op:
        batch_op.drop_column('service_date')
