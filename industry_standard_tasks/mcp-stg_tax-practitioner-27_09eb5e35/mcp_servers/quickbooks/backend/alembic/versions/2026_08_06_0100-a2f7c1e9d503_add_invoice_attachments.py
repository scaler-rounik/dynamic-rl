"""Add invoice_attachments table

Revision ID: a2f7c1e9d503
Revises: f1b6c3d9e720
Create Date: 2026-08-06 01:00:00

Persists files attached to an invoice (jpg/png/pdf). Only the served path is
stored — the bytes live on the backend filesystem (see upload_service).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2f7c1e9d503'
down_revision: Union[str, None] = 'f1b6c3d9e720'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'invoice_attachments',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('invoice_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('url', sa.String(length=512), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('attach_to_email', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column(
            'created_at',
            sa.DateTime(),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('invoice_attachments', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_invoice_attachments_invoice_id'), ['invoice_id'], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table('invoice_attachments', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_invoice_attachments_invoice_id'))
    op.drop_table('invoice_attachments')
