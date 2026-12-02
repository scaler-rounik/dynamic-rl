"""add_agreement_fields

Revision ID: add_agreement_fields_001
Revises: add_agreement_subject_001
Create Date: 2026-05-04 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_agreement_fields_001'
down_revision: Union[str, None] = 'add_agreement_subject_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'agreement_fields',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('agreement_id', sa.String(length=36), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=True),
        sa.Column('type', sa.String(length=64), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False),
        sa.Column('page_index', sa.Integer(), nullable=False),
        sa.Column('x', sa.Float(), nullable=False),
        sa.Column('y', sa.Float(), nullable=False),
        sa.Column('w', sa.Float(), nullable=False),
        sa.Column('h', sa.Float(), nullable=False),
        sa.Column('required', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['agreement_id'], ['agreements.id'],
            name=op.f('fk_agreement_fields_agreement_id_agreements'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['recipient_id'], ['agreement_recipients.id'],
            name=op.f('fk_agreement_fields_recipient_id_agreement_recipients'),
            ondelete='SET NULL',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreement_fields')),
    )
    with op.batch_alter_table('agreement_fields', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_agreement_fields_agreement_id'),
            ['agreement_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('agreement_fields', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agreement_fields_agreement_id'))
    op.drop_table('agreement_fields')
