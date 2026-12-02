"""Add scheduled payment-schedule change columns to nexus_state

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-07-18 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'nexus_state',
        sa.Column('scheduled_frequency', sa.String(length=16), nullable=True),
    )
    op.add_column(
        'nexus_state',
        sa.Column('scheduled_frequency_on', sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('nexus_state', 'scheduled_frequency_on')
    op.drop_column('nexus_state', 'scheduled_frequency')
