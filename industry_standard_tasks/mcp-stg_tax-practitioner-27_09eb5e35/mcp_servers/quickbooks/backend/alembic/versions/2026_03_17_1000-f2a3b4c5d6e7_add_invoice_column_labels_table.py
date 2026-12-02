"""add invoice_column_labels table

Revision ID: f2a3b4c5d6e7
Revises: e6f7a8b9c0d1
Create Date: 2026-03-17 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, None] = "e6f7a8b9c0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "invoice_column_labels",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer, nullable=False, unique=True),
        sa.Column("service_date", sa.String(100), nullable=False, server_default="Service Date"),
        sa.Column("product_service", sa.String(100), nullable=False, server_default="Product/service"),
        sa.Column("sku", sa.String(100), nullable=False, server_default="SKU"),
        sa.Column("description", sa.String(100), nullable=False, server_default="Description"),
        sa.Column("qty", sa.String(100), nullable=False, server_default="Qty"),
        sa.Column("rate", sa.String(100), nullable=False, server_default="Rate"),
        sa.Column("amount", sa.String(100), nullable=False, server_default="Amount"),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )

    # Seed default row for company 1
    op.execute(
        "INSERT INTO invoice_column_labels (company_id, service_date, product_service, sku, description, qty, rate, amount) "
        "VALUES (1, 'Service Date', 'Product/service', 'SKU', 'Description', 'Qty', 'Rate', 'Amount')"
    )


def downgrade() -> None:
    op.drop_table("invoice_column_labels")
