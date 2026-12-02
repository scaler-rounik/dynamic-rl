"""add_sign_tokens_and_submissions

Revision ID: add_sign_tokens_001
Revises: add_folders_001
Create Date: 2026-05-05 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_sign_tokens_001'
down_revision: Union[str, None] = 'add_folders_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'recipient_sign_tokens',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=False),
        sa.Column('token', sa.String(length=128), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['recipient_id'], ['agreement_recipients.id'],
            name=op.f('fk_recipient_sign_tokens_recipient_id_agreement_recipients'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_recipient_sign_tokens')),
    )
    with op.batch_alter_table('recipient_sign_tokens', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_recipient_sign_tokens_token'),
            ['token'], unique=True,
        )
        batch_op.create_index(
            batch_op.f('ix_recipient_sign_tokens_recipient_id'),
            ['recipient_id'], unique=True,
        )

    op.create_table(
        'agreement_field_submissions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=False),
        # `value` carries either a text answer (for text/date/checkbox fields)
        # or a base64 data URL (for signature/initials/image fields). Stored
        # as TEXT so signature PNGs (~tens of KB) fit comfortably.
        sa.Column('value', sa.Text(), nullable=False, server_default=''),
        sa.Column('submitted_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['field_id'], ['agreement_fields.id'],
            name=op.f('fk_agreement_field_submissions_field_id_agreement_fields'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['recipient_id'], ['agreement_recipients.id'],
            name=op.f('fk_agreement_field_submissions_recipient_id_agreement_recipients'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agreement_field_submissions')),
        # Promotes the app-level "one submission per (field, recipient)" rule
        # to a DB guarantee — closes the TOCTOU window where two concurrent
        # /sign/{token}/complete calls both pass the used_at gate and insert.
        sa.UniqueConstraint(
            'field_id', 'recipient_id',
            name=op.f('uq_agreement_field_submissions_field_id_recipient_id'),
        ),
    )
    with op.batch_alter_table('agreement_field_submissions', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_agreement_field_submissions_field_id'),
            ['field_id'], unique=False,
        )
        batch_op.create_index(
            batch_op.f('ix_agreement_field_submissions_recipient_id'),
            ['recipient_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('agreement_field_submissions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agreement_field_submissions_recipient_id'))
        batch_op.drop_index(batch_op.f('ix_agreement_field_submissions_field_id'))
    op.drop_table('agreement_field_submissions')

    with op.batch_alter_table('recipient_sign_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_recipient_sign_tokens_recipient_id'))
        batch_op.drop_index(batch_op.f('ix_recipient_sign_tokens_token'))
    op.drop_table('recipient_sign_tokens')
