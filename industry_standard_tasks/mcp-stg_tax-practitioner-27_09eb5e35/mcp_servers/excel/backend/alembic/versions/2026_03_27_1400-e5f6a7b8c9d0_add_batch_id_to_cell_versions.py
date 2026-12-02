"""add_batch_id_to_cell_versions

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-03-27 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5f6a7b8c9d0'
down_revision: Union[str, None] = 'd4e5f6a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('cell_versions', sa.Column('batch_id', sa.String(36), nullable=True))
    op.create_index('idx_cell_versions_batch', 'cell_versions', ['batch_id'])


def downgrade() -> None:
    op.drop_index('idx_cell_versions_batch', table_name='cell_versions')
    op.drop_column('cell_versions', 'batch_id')
