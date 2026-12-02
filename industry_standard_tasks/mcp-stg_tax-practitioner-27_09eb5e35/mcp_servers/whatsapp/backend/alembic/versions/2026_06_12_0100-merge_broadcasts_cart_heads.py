"""merge broadcasts and cart_msg heads

Revision ID: merge_bc_cart_001
Revises: add_broadcasts_001, cart_msg_001
Create Date: 2026-06-12 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "merge_bc_cart_001"
down_revision: Union[str, None] = ("add_broadcasts_001", "cart_msg_001")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
