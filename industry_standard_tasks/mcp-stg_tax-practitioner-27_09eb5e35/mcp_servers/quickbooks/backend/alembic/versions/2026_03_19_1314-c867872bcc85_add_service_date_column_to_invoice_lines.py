"""Add service_date column to invoice_lines

Revision ID: c867872bcc85
Revises: abcc755500ef
Create Date: 2026-03-19 13:14:31.894663

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c867872bcc85'
down_revision: Union[str, None] = 'abcc755500ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'invoice_lines', sa.Column('service_date', sa.String(length=20), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('invoice_lines', 'service_date')
