"""Add vehicle detail columns

Revision ID: f1b6c3d9e720
Revises: e95d7c2a4816
Create Date: 2026-08-05 01:00:00

The Vehicles tab grew from a bare list into a full details form, so the model
gained vehicle_type, is_primary, purchase_date, service_date and tax_year. The
original `vehicles` migration predates those fields; this backfills them.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1b6c3d9e720'
down_revision: Union[str, None] = 'e95d7c2a4816'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('vehicles', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('vehicle_type', sa.String(length=30), nullable=False, server_default='Car')
        )
        batch_op.add_column(
            sa.Column('is_primary', sa.Boolean(), nullable=False, server_default=sa.text('0'))
        )
        batch_op.add_column(sa.Column('purchase_date', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('service_date', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('tax_year', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('vehicles', schema=None) as batch_op:
        batch_op.drop_column('tax_year')
        batch_op.drop_column('service_date')
        batch_op.drop_column('purchase_date')
        batch_op.drop_column('is_primary')
        batch_op.drop_column('vehicle_type')
