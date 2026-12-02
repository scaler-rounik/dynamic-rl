"""Add payment_methods table.

Revision ID: a1b2c3d4e5f7
Revises: f1a2b3c4d5e6
Create Date: 2026-03-16

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f7"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None

# Default payment methods to seed
DEFAULT_METHODS = [
    ("American Express", True),
    ("Cash", False),
    ("Check", False),
    ("Diners Club", True),
    ("Discover", True),
    ("MasterCard", True),
    ("Visa", True),
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "payment_methods" not in inspector.get_table_names():
        table = op.create_table(
            "payment_methods",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column(
                "is_credit_card", sa.Boolean, nullable=False, server_default="0"
            ),
            sa.Column(
                "created_at",
                sa.DateTime,
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime,
                nullable=True,
            ),
        )
        op.bulk_insert(
            table,
            [{"name": name, "is_credit_card": is_cc} for name, is_cc in DEFAULT_METHODS],
        )


def downgrade() -> None:
    op.drop_table("payment_methods")
