"""add_ignored_conversations_table

Revision ID: 0f4bcba1d6fa
Revises: c04f975f1d88
Create Date: 2026-01-18 17:34:58.733644

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0f4bcba1d6fa'
down_revision: Union[str, None] = 'c04f975f1d88'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if table already exists (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()
    
    if 'ignored_conversations' not in existing_tables:
        op.create_table(
            'ignored_conversations',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('thread_id', sa.Integer(), nullable=True),
            sa.Column('normalized_subject', sa.String(length=998), nullable=False),
            sa.Column('conversation_index', sa.String(length=512), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['thread_id'], ['threads.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_ignored_conversations_conversation_index'), 'ignored_conversations', ['conversation_index'], unique=False)
        op.create_index(op.f('ix_ignored_conversations_normalized_subject'), 'ignored_conversations', ['normalized_subject'], unique=False)
        op.create_index(op.f('ix_ignored_conversations_thread_id'), 'ignored_conversations', ['thread_id'], unique=False)
        op.create_index(op.f('ix_ignored_conversations_user_id'), 'ignored_conversations', ['user_id'], unique=False)
    
    # Add is_pinned index if it doesn't exist
    indexes = [idx['name'] for idx in inspector.get_indexes('messages')]
    if 'ix_messages_is_pinned' not in indexes:
        with op.batch_alter_table('messages', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_messages_is_pinned'), ['is_pinned'], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()
    
    if 'ignored_conversations' in existing_tables:
        op.drop_index(op.f('ix_ignored_conversations_user_id'), table_name='ignored_conversations')
        op.drop_index(op.f('ix_ignored_conversations_thread_id'), table_name='ignored_conversations')
        op.drop_index(op.f('ix_ignored_conversations_normalized_subject'), table_name='ignored_conversations')
        op.drop_index(op.f('ix_ignored_conversations_conversation_index'), table_name='ignored_conversations')
        op.drop_table('ignored_conversations')
    
    indexes = [idx['name'] for idx in inspector.get_indexes('messages')]
    if 'ix_messages_is_pinned' in indexes:
        with op.batch_alter_table('messages', schema=None) as batch_op:
            batch_op.drop_index(batch_op.f('ix_messages_is_pinned'))

