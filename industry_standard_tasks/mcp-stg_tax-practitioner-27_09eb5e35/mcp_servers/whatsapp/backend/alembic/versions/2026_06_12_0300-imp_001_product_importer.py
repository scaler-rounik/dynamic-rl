"""add importer information columns to products

WhatsApp's add/edit catalogue item form shows an "Importer information" section
when the country of origin is foreign (Indian law requires importer details for
imported goods). All fields are optional; ``importer_not_applicable`` marks a
service / non-physical good.

Revision ID: imp_001
Revises: bc_lbl_001
Create Date: 2026-06-12 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "imp_001"
down_revision: Union[str, None] = "bc_lbl_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column(
            "importer_not_applicable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column("products", sa.Column("importer_name", sa.String(length=200), nullable=True))
    op.add_column("products", sa.Column("importer_address_line1", sa.String(length=300), nullable=True))
    op.add_column("products", sa.Column("importer_address_line2", sa.String(length=300), nullable=True))
    op.add_column("products", sa.Column("importer_city", sa.String(length=120), nullable=True))
    op.add_column("products", sa.Column("importer_region", sa.String(length=120), nullable=True))
    op.add_column("products", sa.Column("importer_country", sa.String(length=80), nullable=True))
    op.add_column("products", sa.Column("importer_zip", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "importer_zip")
    op.drop_column("products", "importer_country")
    op.drop_column("products", "importer_region")
    op.drop_column("products", "importer_city")
    op.drop_column("products", "importer_address_line2")
    op.drop_column("products", "importer_address_line1")
    op.drop_column("products", "importer_name")
    op.drop_column("products", "importer_not_applicable")
