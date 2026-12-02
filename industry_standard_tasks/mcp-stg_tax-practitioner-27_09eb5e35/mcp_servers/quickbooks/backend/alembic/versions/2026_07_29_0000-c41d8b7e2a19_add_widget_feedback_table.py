"""Add widget_feedback table

Revision ID: c41d8b7e2a19
Revises: be159184f788
Create Date: 2026-07-29 00:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c41d8b7e2a19'
down_revision: Union[str, None] = 'be159184f788'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'widget_feedback',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('widget', sa.String(length=64), nullable=False),
        sa.Column('rating', sa.String(length=4), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('widget_feedback', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_widget_feedback_widget'), ['widget'], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table('widget_feedback', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_widget_feedback_widget'))
    op.drop_table('widget_feedback')
