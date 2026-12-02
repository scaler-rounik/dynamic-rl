"""add_purchase_description_to_items

Revision ID: b4e6f8a0c2d3
Revises: a3d5f7b9c1e2
Create Date: 2026-03-16 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "b4e6f8a0c2d3"
down_revision: Union[str, Sequence[str], None] = "a3d5f7b9c1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column("purchase_description", sa.String(500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("items", "purchase_description")
