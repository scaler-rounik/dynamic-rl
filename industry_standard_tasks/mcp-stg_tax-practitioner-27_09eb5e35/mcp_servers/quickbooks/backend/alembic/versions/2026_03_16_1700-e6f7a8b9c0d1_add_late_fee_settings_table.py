"""add late_fee_settings table

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-03-16 17:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e6f7a8b9c0d1"
down_revision: Union[str, None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "late_fee_settings",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer, nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("fee_type", sa.String(20), nullable=False, server_default="flat"),
        sa.Column("amount", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("rate", sa.Float, nullable=False, server_default=sa.text("0.0")),
        sa.Column("frequency", sa.String(50), nullable=False, server_default="Once per invoice"),
        sa.Column("grace_period", sa.String(20), nullable=False, server_default="None"),
        sa.Column("apply_sales_tax", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("apply_upfront_flat_fee", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("late_fee_settings")
