"""Add notification preference columns to business_profile

Revision ID: a1b2c3d4e5f6
Revises: 4a38152787c3
Create Date: 2026-07-17 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '4a38152787c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'business_profile',
        sa.Column(
            'notify_due_date_reminders',
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        'business_profile',
        sa.Column(
            'notify_linked_account_disconnect',
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )


def downgrade() -> None:
    op.drop_column('business_profile', 'notify_linked_account_disconnect')
    op.drop_column('business_profile', 'notify_due_date_reminders')
