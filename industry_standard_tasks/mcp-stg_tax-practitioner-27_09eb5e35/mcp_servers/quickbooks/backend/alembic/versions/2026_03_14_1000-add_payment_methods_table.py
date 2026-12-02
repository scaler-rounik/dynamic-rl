"""add payment methods table

Revision ID: c5h9i1g3d4e6
Revises: b4g8h0f2c3d5
Create Date: 2026-03-14 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c5h9i1g3d4e6"
down_revision: Union[str, None] = "b4g8h0f2c3d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No-op: payment_methods table already created by revision a1b2c3d4e5f7
    pass


def downgrade() -> None:
    pass
