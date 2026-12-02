"""add_file_path_to_recent_items

Revision ID: add_recent_path_001
Revises: add_recent_001
Create Date: 2026-04-30 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_recent_path_001'
down_revision: Union[str, None] = 'add_recent_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('recent_items', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('file_path', sa.String(length=1024), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table('recent_items', schema=None) as batch_op:
        batch_op.drop_column('file_path')
