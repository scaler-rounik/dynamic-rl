"""add deleted_at to uploaded_files

Revision ID: add_uploaded_deleted_at_001
Revises: a2a4fd7deeb5
Create Date: 2026-05-05 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_uploaded_deleted_at_001'
down_revision: Union[str, None] = 'a2a4fd7deeb5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('uploaded_files', schema=None) as batch_op:
        batch_op.add_column(sa.Column('deleted_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('uploaded_files', schema=None) as batch_op:
        batch_op.drop_column('deleted_at')
