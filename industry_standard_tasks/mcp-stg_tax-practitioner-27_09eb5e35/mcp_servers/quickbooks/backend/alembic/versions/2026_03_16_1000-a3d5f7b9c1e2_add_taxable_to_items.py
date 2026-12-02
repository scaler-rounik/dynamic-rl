"""add_taxable_to_items

Revision ID: a3d5f7b9c1e2
Revises: f2c1b0a9e8d7
Create Date: 2026-03-16 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a3d5f7b9c1e2"
down_revision: Union[str, Sequence[str], None] = "f2c1b0a9e8d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column("taxable", sa.Boolean(), nullable=True, server_default=sa.text("1")),
    )


def downgrade() -> None:
    op.drop_column("items", "taxable")
