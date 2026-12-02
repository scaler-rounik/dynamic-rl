"""Add accounts.is_bank_connected

Revision ID: f3a9d15c8b70
Revises: e91c4b7a2d63
Create Date: 2026-07-31 02:00:00

Tracks whether a bank/credit-card account still has a live bank feed. Disconnecting
from the Bank transactions edit-account panel flips this off, which drops the
account's tile from the bank feed while leaving the chart-of-accounts entry intact.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3a9d15c8b70'
down_revision: Union[str, None] = 'e91c4b7a2d63'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'is_bank_connected',
                sa.Boolean(),
                nullable=False,
                server_default=sa.text('1'),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.drop_column('is_bank_connected')
