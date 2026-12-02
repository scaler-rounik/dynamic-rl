"""add_shared_with_me_files

Revision ID: add_shared_with_me_001
Revises: 5c89048b6cee
Create Date: 2026-05-05 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_shared_with_me_001'
down_revision: Union[str, None] = '5c89048b6cee'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'shared_with_me_files',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('recipient_id', sa.String(length=64), nullable=False),
        sa.Column('sender_id', sa.String(length=64), nullable=False),
        sa.Column('file_id', sa.String(length=36), nullable=False),
        sa.Column('sharing', sa.String(length=32), nullable=False),
        sa.Column('opened', sa.Boolean(), nullable=False),
        sa.Column('shared_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['recipient_id'], ['users.id'],
            name=op.f('fk_shared_with_me_files_recipient_id_users'),
        ),
        sa.ForeignKeyConstraint(
            ['sender_id'], ['users.id'],
            name=op.f('fk_shared_with_me_files_sender_id_users'),
        ),
        sa.ForeignKeyConstraint(
            ['file_id'], ['uploaded_files.id'],
            name=op.f('fk_shared_with_me_files_file_id_uploaded_files'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_shared_with_me_files')),
    )
    with op.batch_alter_table('shared_with_me_files', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_shared_with_me_files_recipient_id'),
            ['recipient_id'], unique=False,
        )
        batch_op.create_index(
            batch_op.f('ix_shared_with_me_files_sender_id'),
            ['sender_id'], unique=False,
        )
        batch_op.create_index(
            batch_op.f('ix_shared_with_me_files_file_id'),
            ['file_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('shared_with_me_files', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_shared_with_me_files_file_id'))
        batch_op.drop_index(batch_op.f('ix_shared_with_me_files_sender_id'))
        batch_op.drop_index(batch_op.f('ix_shared_with_me_files_recipient_id'))
    op.drop_table('shared_with_me_files')
