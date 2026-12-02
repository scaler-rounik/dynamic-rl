"""add categories (up to 3) to business_profiles

Revision ID: add_bp_categories_001
Revises: add_bp_cover_001
Create Date: 2026-06-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_bp_categories_001"
down_revision: Union[str, None] = "add_bp_cover_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("business_profiles", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "categories",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("business_profiles", schema=None) as batch_op:
        batch_op.drop_column("categories")
