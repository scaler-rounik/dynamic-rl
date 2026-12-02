"""Add scheduled business-name and freight-taxability change columns

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-07-18 17:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a7b8c9d0e1f2'
down_revision: Union[str, None] = 'f6a7b8c9d0e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'nexus_state',
        sa.Column('scheduled_business_name', sa.String(length=255), nullable=True),
    )
    op.add_column(
        'nexus_state',
        sa.Column('scheduled_business_name_on', sa.Date(), nullable=True),
    )
    op.add_column(
        'nexus_state',
        sa.Column('scheduled_shipping_taxable', sa.Boolean(), nullable=True),
    )
    op.add_column(
        'nexus_state',
        sa.Column('scheduled_shipping_taxable_on', sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('nexus_state', 'scheduled_shipping_taxable_on')
    op.drop_column('nexus_state', 'scheduled_shipping_taxable')
    op.drop_column('nexus_state', 'scheduled_business_name_on')
    op.drop_column('nexus_state', 'scheduled_business_name')
