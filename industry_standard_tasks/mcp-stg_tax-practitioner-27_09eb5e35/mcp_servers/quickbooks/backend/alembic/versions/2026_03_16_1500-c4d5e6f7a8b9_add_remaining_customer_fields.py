"""Add remaining customer drawer fields (payment, tax, opening balance, etc.)

Revision ID: c4d5e6f7a8b9
Revises: b2c3d4e5f6a8
Create Date: 2026-03-16

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c4d5e6f7a8b9"
down_revision = "b2c3d4e5f6a8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("customers") as batch_op:
        batch_op.add_column(
            sa.Column("primary_payment_method", sa.String(100), nullable=True)
        )
        batch_op.add_column(
            sa.Column("sales_form_delivery", sa.String(100), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "language",
                sa.String(50),
                nullable=False,
                server_default="English",
            )
        )
        batch_op.add_column(
            sa.Column(
                "credit_limit",
                sa.Float(),
                nullable=False,
                server_default="0.0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "email_marketing_consent",
                sa.Boolean(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "bill_parent_customer",
                sa.Boolean(),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column("customer_type", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("exemption_details", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "is_taxable",
                sa.Boolean(),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column("default_tax_code", sa.String(100), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "opening_balance",
                sa.Float(),
                nullable=False,
                server_default="0.0",
            )
        )
        batch_op.add_column(
            sa.Column("opening_balance_date", sa.String(20), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("customers") as batch_op:
        batch_op.drop_column("opening_balance_date")
        batch_op.drop_column("opening_balance")
        batch_op.drop_column("default_tax_code")
        batch_op.drop_column("is_taxable")
        batch_op.drop_column("exemption_details")
        batch_op.drop_column("customer_type")
        batch_op.drop_column("bill_parent_customer")
        batch_op.drop_column("email_marketing_consent")
        batch_op.drop_column("credit_limit")
        batch_op.drop_column("language")
        batch_op.drop_column("sales_form_delivery")
        batch_op.drop_column("primary_payment_method")
