"""add_user_and_new_value_to_cell_versions

Revision ID: a1b2c3d4e5f6
Revises: efa30eb78f21
Create Date: 2026-03-11 19:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = 'efa30eb78f21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Use batch mode for SQLite ALTER TABLE support (including FK constraints)
    with op.batch_alter_table('cell_versions') as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('new_value', sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            'fk_cell_versions_user_id',
            'users',
            ['user_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_index('idx_cell_versions_user', ['user_id'])


def downgrade() -> None:
    with op.batch_alter_table('cell_versions') as batch_op:
        batch_op.drop_index('idx_cell_versions_user')
        batch_op.drop_constraint('fk_cell_versions_user_id', type_='foreignkey')
        batch_op.drop_column('new_value')
        batch_op.drop_column('user_id')
