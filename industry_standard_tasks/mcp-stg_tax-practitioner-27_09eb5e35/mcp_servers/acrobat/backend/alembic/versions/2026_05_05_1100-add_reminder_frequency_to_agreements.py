"""add_reminder_frequency_to_agreements

Revision ID: add_reminder_frequency_001
Revises: add_agreement_fields_001
Create Date: 2026-05-05 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_reminder_frequency_001'
down_revision: Union[str, None] = 'add_agreement_fields_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('agreements', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'reminder_frequency',
                sa.String(length=64),
                nullable=False,
                server_default='None',
            )
        )


def downgrade() -> None:
    with op.batch_alter_table('agreements', schema=None) as batch_op:
        batch_op.drop_column('reminder_frequency')
