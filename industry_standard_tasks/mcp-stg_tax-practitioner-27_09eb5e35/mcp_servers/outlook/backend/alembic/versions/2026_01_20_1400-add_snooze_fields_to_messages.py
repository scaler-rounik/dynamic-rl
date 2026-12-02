"""add_snooze_fields_to_messages

Revision ID: f5e6d7c8b9a0
Revises: 9c1d2e3f4a5b
Create Date: 2026-01-20 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f5e6d7c8b9a0'
down_revision: Union[str, None] = '9c1d2e3f4a5b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if columns already exist before adding them (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('messages')]

    with op.batch_alter_table('messages', schema=None) as batch_op:
        # Add snoozed_until column
        if 'snoozed_until' not in columns:
            batch_op.add_column(sa.Column('snoozed_until', sa.DateTime(), nullable=True))
            batch_op.create_index('ix_messages_snoozed_until', ['snoozed_until'], unique=False)

        # Add original_folder_id column
        if 'original_folder_id' not in columns:
            batch_op.add_column(sa.Column('original_folder_id', sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                'fk_messages_original_folder_id',
                'folders',
                ['original_folder_id'],
                ['id'],
                ondelete='SET NULL'
            )


def downgrade() -> None:
    # Check if columns exist before dropping them (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('messages')]

    with op.batch_alter_table('messages', schema=None) as batch_op:
        # Drop original_folder_id column
        if 'original_folder_id' in columns:
            batch_op.drop_constraint('fk_messages_original_folder_id', type_='foreignkey')
            batch_op.drop_column('original_folder_id')

        # Drop snoozed_until column
        if 'snoozed_until' in columns:
            batch_op.drop_index('ix_messages_snoozed_until')
            batch_op.drop_column('snoozed_until')
