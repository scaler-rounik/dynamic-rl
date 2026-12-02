"""add_users_and_agreements

Revision ID: add_agreements_001
Revises: add_uploaded_files_001
Create Date: 2026-04-29 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_agreements_001'
down_revision: Union[str, None] = 'add_uploaded_files_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    )

    op.create_table(
        'agreements',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=512), nullable=False),
        sa.Column('file_id', sa.String(length=36), nullable=True),
        sa.Column('sender_id', sa.String(length=64), nullable=False),
        sa.Column('sender_name', sa.String(length=255), nullable=False),
        sa.Column('sender_email', sa.String(length=255), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('sent_at', sa.DateTime(), nullable=False),
        sa.Column('cancelled_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['file_id'], ['uploaded_files.id'],
            name=op.f('fk_agreements_file_id_uploaded_files'),
            ondelete='SET NULL',
        ),
        sa.ForeignKeyConstraint(
            ['sender_id'], ['users.id'],
            name=op.f('fk_agreements_sender_id_users'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreements')),
    )

    op.create_table(
        'agreement_recipients',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('agreement_id', sa.String(length=36), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('signed_at', sa.DateTime(), nullable=True),
        sa.Column('bounced_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ['agreement_id'], ['agreements.id'],
            name=op.f('fk_agreement_recipients_agreement_id_agreements'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreement_recipients')),
    )
    with op.batch_alter_table('agreement_recipients', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_agreement_recipients_agreement_id'),
            ['agreement_id'], unique=False,
        )

    op.create_table(
        'agreement_activity',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('agreement_id', sa.String(length=36), nullable=False),
        sa.Column('type', sa.String(length=32), nullable=False),
        sa.Column('actor_name', sa.String(length=255), nullable=False),
        sa.Column('actor_email', sa.String(length=255), nullable=False),
        sa.Column('target_email', sa.String(length=255), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['agreement_id'], ['agreements.id'],
            name=op.f('fk_agreement_activity_agreement_id_agreements'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreement_activity')),
    )
    with op.batch_alter_table('agreement_activity', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_agreement_activity_agreement_id'),
            ['agreement_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('agreement_activity', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agreement_activity_agreement_id'))
    op.drop_table('agreement_activity')
    with op.batch_alter_table('agreement_recipients', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agreement_recipients_agreement_id'))
    op.drop_table('agreement_recipients')
    op.drop_table('agreements')
    op.drop_table('users')
