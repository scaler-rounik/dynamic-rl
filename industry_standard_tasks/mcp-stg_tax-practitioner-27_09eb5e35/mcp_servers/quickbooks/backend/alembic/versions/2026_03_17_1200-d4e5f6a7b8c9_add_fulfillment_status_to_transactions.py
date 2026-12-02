"""add fulfillment_status to transactions

Revision ID: f7a8b9c0d1e2
Revises: a3d5f7b9c1e2
Create Date: 2026-03-17 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, None] = "a3d5f7b9c1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("fulfillment_status", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("transactions", "fulfillment_status")
