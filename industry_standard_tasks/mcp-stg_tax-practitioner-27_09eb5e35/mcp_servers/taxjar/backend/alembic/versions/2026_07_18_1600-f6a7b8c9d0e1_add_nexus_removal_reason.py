"""Add nexus_removal_reason column to nexus_state

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-07-18 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f6a7b8c9d0e1'
down_revision: Union[str, None] = 'e5f6a7b8c9d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'nexus_state',
        sa.Column('nexus_removal_reason', sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('nexus_state', 'nexus_removal_reason')
