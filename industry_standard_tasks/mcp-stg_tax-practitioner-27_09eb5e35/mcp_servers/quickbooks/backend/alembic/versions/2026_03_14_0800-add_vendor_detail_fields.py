"""add vendor detail fields

Revision ID: a3f7d9e1b2c4
Revises: be1b794bcd7c
Create Date: 2026-03-14 08:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a3f7d9e1b2c4"
down_revision: Union[str, None] = "be1b794bcd7c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("vendors", schema=None) as batch_op:
        # Name fields
        batch_op.add_column(sa.Column("title", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("first_name", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("middle_name", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("last_name", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("suffix", sa.String(20), nullable=True))
        # Contact fields
        batch_op.add_column(sa.Column("mobile_number", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("fax", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("other_phone", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("website", sa.String(255), nullable=True))
        batch_op.add_column(
            sa.Column("name_to_print_on_checks", sa.String(255), nullable=True)
        )
        # Address fields
        batch_op.add_column(
            sa.Column("street_address_1", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("street_address_2", sa.String(255), nullable=True)
        )
        batch_op.add_column(sa.Column("city", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("state", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("zip_code", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("country", sa.String(100), nullable=True))
        # Notes
        batch_op.add_column(sa.Column("notes", sa.Text(), nullable=True))
        # Bill Pay ACH info
        batch_op.add_column(
            sa.Column("bank_account_number", sa.String(50), nullable=True)
        )
        batch_op.add_column(sa.Column("routing_number", sa.String(50), nullable=True))
        # Additional info
        batch_op.add_column(sa.Column("billing_rate", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("terms", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("account_no", sa.String(100), nullable=True))
        batch_op.add_column(
            sa.Column("default_expense_category_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("opening_balance", sa.String(50), nullable=True)
        )
        batch_op.add_column(
            sa.Column("opening_balance_date", sa.String(20), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_vendor_default_expense_category",
            "accounts",
            ["default_expense_category_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("vendors", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_vendor_default_expense_category", type_="foreignkey"
        )
        batch_op.drop_column("opening_balance_date")
        batch_op.drop_column("opening_balance")
        batch_op.drop_column("default_expense_category_id")
        batch_op.drop_column("account_no")
        batch_op.drop_column("terms")
        batch_op.drop_column("billing_rate")
        batch_op.drop_column("routing_number")
        batch_op.drop_column("bank_account_number")
        batch_op.drop_column("notes")
        batch_op.drop_column("country")
        batch_op.drop_column("zip_code")
        batch_op.drop_column("state")
        batch_op.drop_column("city")
        batch_op.drop_column("street_address_2")
        batch_op.drop_column("street_address_1")
        batch_op.drop_column("name_to_print_on_checks")
        batch_op.drop_column("website")
        batch_op.drop_column("other_phone")
        batch_op.drop_column("fax")
        batch_op.drop_column("mobile_number")
        batch_op.drop_column("suffix")
        batch_op.drop_column("last_name")
        batch_op.drop_column("middle_name")
        batch_op.drop_column("first_name")
        batch_op.drop_column("title")
