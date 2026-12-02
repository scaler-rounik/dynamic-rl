"""Add payment_instructions to invoices

Revision ID: cd8b8207619e
Revises: c867872bcc85
Create Date: 2026-03-19 13:34:27.586291

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cd8b8207619e'
down_revision: Union[str, None] = 'c867872bcc85'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('invoices', sa.Column('payment_instructions', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('invoices', 'payment_instructions')
