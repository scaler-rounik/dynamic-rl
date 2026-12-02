"""add customer detail fields

Revision ID: b4g8h0f2c3d5
Revises: a3f7d9e1b2c4
Create Date: 2026-03-14 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4g8h0f2c3d5"
down_revision: Union[str, None] = "a3f7d9e1b2c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No-op: these columns are already added by the other migration branch
    # (add_customer_drawer_fields, add_remaining_customer_fields,
    # add_website_mobile_fax_to_customers)
    pass


def downgrade() -> None:
    pass
