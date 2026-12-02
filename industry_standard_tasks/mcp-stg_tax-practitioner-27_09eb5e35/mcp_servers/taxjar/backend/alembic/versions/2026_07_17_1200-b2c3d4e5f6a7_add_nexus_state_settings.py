"""Add per-state registration settings columns to nexus_state

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-07-17 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('nexus_state', sa.Column('business_name', sa.String(length=255), nullable=True))
    op.add_column('nexus_state', sa.Column('state_tax_id', sa.String(length=64), nullable=True))
    op.add_column('nexus_state', sa.Column('license_type', sa.String(length=64), nullable=True))
    op.add_column('nexus_state', sa.Column('license_effective_on', sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column('nexus_state', 'license_effective_on')
    op.drop_column('nexus_state', 'license_type')
    op.drop_column('nexus_state', 'state_tax_id')
    op.drop_column('nexus_state', 'business_name')
