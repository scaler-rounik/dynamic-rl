"""Add billable, tax, customer_id, category, customer_name to transaction_lines.

Revision ID: f8a9b0c1d2e3
Revises: e7f0g1h2i3j4
Create Date: 2026-03-15 01:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers
revision = "f8a9b0c1d2e3"
down_revision = "e7f0g1h2i3j4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("transaction_lines") as batch_op:
        batch_op.add_column(
            sa.Column("category", sa.String(255), nullable=True),
        )
        batch_op.add_column(
            sa.Column("billable", sa.Boolean(), nullable=False, server_default="0"),
        )
        batch_op.add_column(
            sa.Column("tax", sa.Boolean(), nullable=False, server_default="0"),
        )
        batch_op.add_column(
            sa.Column("customer_id", sa.Integer(), nullable=True),
        )
        batch_op.add_column(
            sa.Column("customer_name", sa.String(255), nullable=True),
        )
        batch_op.create_foreign_key(
            "fk_txn_lines_customer",
            "customers",
            ["customer_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("transaction_lines") as batch_op:
        batch_op.drop_constraint("fk_txn_lines_customer", type_="foreignkey")
        batch_op.drop_column("customer_name")
        batch_op.drop_column("customer_id")
        batch_op.drop_column("tax")
        batch_op.drop_column("billable")
        batch_op.drop_column("category")
