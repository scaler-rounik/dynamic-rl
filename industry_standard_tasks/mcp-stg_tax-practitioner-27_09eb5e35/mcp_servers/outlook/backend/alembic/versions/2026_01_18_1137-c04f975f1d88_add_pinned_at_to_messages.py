"""add_pinned_at_to_messages

Revision ID: c04f975f1d88
Revises: 7497b61d9980
Create Date: 2026-01-18 11:37:46.902271

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c04f975f1d88'
down_revision: Union[str, None] = '7497b61d9980'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if column already exists before adding it (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('messages')]
    indexes = [idx['name'] for idx in inspector.get_indexes('messages')]
    
    if 'pinned_at' not in columns:
        with op.batch_alter_table('messages', schema=None) as batch_op:
            batch_op.add_column(sa.Column('pinned_at', sa.DateTime(), nullable=True))
            # Only create index if it doesn't exist
            if 'ix_messages_pinned_at' not in indexes:
                batch_op.create_index(batch_op.f('ix_messages_pinned_at'), ['pinned_at'], unique=False)
    elif 'ix_messages_pinned_at' not in indexes:
        # Column exists but index doesn't - create index only
        with op.batch_alter_table('messages', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_messages_pinned_at'), ['pinned_at'], unique=False)


def downgrade() -> None:
    # Check if column exists before dropping it (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('messages')]
    
    if 'pinned_at' in columns:
        with op.batch_alter_table('messages', schema=None) as batch_op:
            # Check if index exists before dropping it
            indexes = [idx['name'] for idx in inspector.get_indexes('messages')]
            if 'ix_messages_pinned_at' in indexes:
                batch_op.drop_index(batch_op.f('ix_messages_pinned_at'))
            batch_op.drop_column('pinned_at')

