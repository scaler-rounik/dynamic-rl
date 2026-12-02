"""add_agreement_templates

Revision ID: add_agreement_templates_001
Revises: add_reminder_frequency_001
Create Date: 2026-05-05 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_agreement_templates_001'
down_revision: Union[str, None] = 'add_reminder_frequency_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'agreement_templates',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=512), nullable=False),
        sa.Column('subject', sa.Text(), nullable=False, server_default=''),
        sa.Column('message', sa.Text(), nullable=False, server_default=''),
        sa.Column(
            'reminder_frequency',
            sa.String(length=64),
            nullable=False,
            server_default='None',
        ),
        sa.Column('file_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'],
            name=op.f('fk_agreement_templates_user_id_users'),
        ),
        sa.ForeignKeyConstraint(
            ['file_id'], ['uploaded_files.id'],
            name=op.f('fk_agreement_templates_file_id_uploaded_files'),
            ondelete='SET NULL',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreement_templates')),
    )
    with op.batch_alter_table('agreement_templates', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_agreement_templates_user_id'),
            ['user_id'], unique=False,
        )

    op.create_table(
        'agreement_template_fields',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('template_id', sa.String(length=36), nullable=False),
        sa.Column('recipient_index', sa.Integer(), nullable=True),
        sa.Column('type', sa.String(length=64), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False, server_default=''),
        sa.Column('page_index', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('x', sa.Float(), nullable=False),
        sa.Column('y', sa.Float(), nullable=False),
        sa.Column('w', sa.Float(), nullable=False),
        sa.Column('h', sa.Float(), nullable=False),
        sa.Column('required', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['template_id'], ['agreement_templates.id'],
            name=op.f('fk_agreement_template_fields_template_id_agreement_templates'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreement_template_fields')),
    )
    with op.batch_alter_table('agreement_template_fields', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_agreement_template_fields_template_id'),
            ['template_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('agreement_template_fields', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agreement_template_fields_template_id'))
    op.drop_table('agreement_template_fields')
    with op.batch_alter_table('agreement_templates', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agreement_templates_user_id'))
    op.drop_table('agreement_templates')
