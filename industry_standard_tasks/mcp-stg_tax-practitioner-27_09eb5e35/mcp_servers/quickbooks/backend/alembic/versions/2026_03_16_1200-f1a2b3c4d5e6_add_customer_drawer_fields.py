"""Add customer drawer fields (title, middle_name, suffix, cc/bcc, addresses, notes, etc.)

Revision ID: f1a2b3c4d5e6
Revises: None
Create Date: 2026-03-16

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "f1a2b3c4d5e6"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("customers") as batch_op:
        batch_op.add_column(sa.Column("title", sa.String(16), nullable=True))
        batch_op.add_column(sa.Column("middle_name", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("suffix", sa.String(16), nullable=True))
        batch_op.add_column(sa.Column("cc_email", sa.String(200), nullable=True))
        batch_op.add_column(sa.Column("bcc_email", sa.String(200), nullable=True))
        batch_op.add_column(sa.Column("other_phone", sa.String(50), nullable=True))
        batch_op.add_column(
            sa.Column("billing_street1", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("billing_street2", sa.String(255), nullable=True)
        )
        batch_op.add_column(sa.Column("billing_city", sa.String(255), nullable=True))
        batch_op.add_column(sa.Column("billing_state", sa.String(255), nullable=True))
        batch_op.add_column(sa.Column("billing_zip", sa.String(30), nullable=True))
        batch_op.add_column(
            sa.Column("billing_country", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("shipping_street1", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("shipping_street2", sa.String(255), nullable=True)
        )
        batch_op.add_column(sa.Column("shipping_city", sa.String(255), nullable=True))
        batch_op.add_column(
            sa.Column("shipping_state", sa.String(255), nullable=True)
        )
        batch_op.add_column(sa.Column("shipping_zip", sa.String(30), nullable=True))
        batch_op.add_column(
            sa.Column("shipping_country", sa.String(255), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "shipping_same_as_billing",
                sa.Boolean(),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(sa.Column("notes", sa.String(4000), nullable=True))
        batch_op.add_column(sa.Column("check_name", sa.String(110), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("customers") as batch_op:
        batch_op.drop_column("check_name")
        batch_op.drop_column("notes")
        batch_op.drop_column("shipping_same_as_billing")
        batch_op.drop_column("shipping_country")
        batch_op.drop_column("shipping_zip")
        batch_op.drop_column("shipping_state")
        batch_op.drop_column("shipping_city")
        batch_op.drop_column("shipping_street2")
        batch_op.drop_column("shipping_street1")
        batch_op.drop_column("billing_country")
        batch_op.drop_column("billing_zip")
        batch_op.drop_column("billing_state")
        batch_op.drop_column("billing_city")
        batch_op.drop_column("billing_street2")
        batch_op.drop_column("billing_street1")
        batch_op.drop_column("other_phone")
        batch_op.drop_column("bcc_email")
        batch_op.drop_column("cc_email")
        batch_op.drop_column("suffix")
        batch_op.drop_column("middle_name")
        batch_op.drop_column("title")
