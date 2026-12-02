"""add customer types table

Revision ID: d6i0j2h4e5f7
Revises: c5h9i1g3d4e6
Create Date: 2026-03-14 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d6i0j2h4e5f7"
down_revision: Union[str, None] = "c5h9i1g3d4e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No-op: customer_types table already created by revision b2c3d4e5f6a8
    pass


def downgrade() -> None:
    pass
