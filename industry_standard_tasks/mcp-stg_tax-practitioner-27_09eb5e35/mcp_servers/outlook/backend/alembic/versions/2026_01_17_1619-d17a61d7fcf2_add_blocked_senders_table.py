"""add_blocked_senders_table

Revision ID: d17a61d7fcf2
Revises: e0ece005ac85
Create Date: 2026-01-17 16:19:03.624604

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd17a61d7fcf2'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('blocked_senders',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('blocked_senders', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_blocked_senders_email'), ['email'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('blocked_senders', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_blocked_senders_email'))
    op.drop_table('blocked_senders')

