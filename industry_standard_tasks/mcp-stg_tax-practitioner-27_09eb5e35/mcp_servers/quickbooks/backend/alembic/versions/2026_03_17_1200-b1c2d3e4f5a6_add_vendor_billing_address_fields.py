"""Add vendor billing address fields

Revision ID: b1c2d3e4f5a6
Revises: f72046e27e44
Create Date: 2026-03-17 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b1c2d3e4f5a6'
down_revision: Union[str, None] = 'f72046e27e44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('vendors', sa.Column('billing_address_line1', sa.String(255), nullable=True))
    op.add_column('vendors', sa.Column('billing_address_city', sa.String(100), nullable=True))
    op.add_column('vendors', sa.Column('billing_address_state', sa.String(100), nullable=True))
    op.add_column('vendors', sa.Column('billing_address_zip', sa.String(20), nullable=True))
    op.add_column('vendors', sa.Column('billing_address_country', sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column('vendors', 'billing_address_country')
    op.drop_column('vendors', 'billing_address_zip')
    op.drop_column('vendors', 'billing_address_state')
    op.drop_column('vendors', 'billing_address_city')
    op.drop_column('vendors', 'billing_address_line1')
