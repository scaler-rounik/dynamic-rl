"""Add summary template columns + state_summary_section_row table

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-07-20 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c9d0e1f2a3b4'
down_revision: Union[str, None] = 'b8c9d0e1f2a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


MONEY = sa.Numeric(14, 2)

# Nullable per-template split columns added to state_summary.
_MONEY_COLUMNS = [
    "exclusions",
    "state_tax",
    "county_tax",
    "district_tax",
    "district_taxable_sales",
    "wholesaling_sales",
    "wholesaling_tax",
    "retailing_sales",
    "retailing_tax",
    "grocery_taxable_sales",
    "grocery_tax",
    "bo_retailing_sales",
    "bo_retailing_tax",
    "bo_wholesaling_sales",
    "bo_wholesaling_tax",
    "bo_services_sales",
    "bo_services_tax",
    "bo_credit",
    "bo_total",
    "service_fee",
    "vendor_compensation",
    "dealer_discount",
    "collection_allowance",
    "seller_discount",
    "grocery_discount",
    "vendor_collection_credit",
    "accounting_credit",
    "excess_accounting_credit",
    "credit_amount",
]


def upgrade() -> None:
    with op.batch_alter_table("state_summary", schema=None) as batch_op:
        for name in _MONEY_COLUMNS:
            batch_op.add_column(sa.Column(name, MONEY, nullable=True))
        batch_op.add_column(sa.Column("credit_label", sa.String(length=64), nullable=True))

    op.create_table(
        "state_summary_section_row",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("state_summary_id", sa.Integer(), nullable=False),
        sa.Column("section_id", sa.String(length=32), nullable=False),
        sa.Column("group_title", sa.String(length=128), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_total", sa.Boolean(), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=True),
        sa.Column("rate", sa.Numeric(6, 4), nullable=True),
        sa.Column("values_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["state_summary_id"], ["state_summary.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("state_summary_section_row", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_state_summary_section_row_state_summary_id"),
            ["state_summary_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("state_summary_section_row", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_state_summary_section_row_state_summary_id"))
    op.drop_table("state_summary_section_row")

    with op.batch_alter_table("state_summary", schema=None) as batch_op:
        batch_op.drop_column("credit_label")
        for name in reversed(_MONEY_COLUMNS):
            batch_op.drop_column(name)
