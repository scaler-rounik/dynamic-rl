"""add_product_service_to_split_lines

Revision ID: 365955c19dfe
Revises: 804d9f304aff
Create Date: 2026-03-31 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "365955c19dfe"
down_revision: Union[str, None] = "804d9f304aff"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("bank_transaction_split_lines") as batch_op:
        batch_op.add_column(
            sa.Column("line_type", sa.String(20), nullable=False, server_default="category")
        )
        batch_op.add_column(sa.Column("item_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("item_name", sa.String(255), nullable=True))
        batch_op.add_column(sa.Column("qty", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("rate", sa.Float(), nullable=True))
        # Make category nullable (product_service lines may not have one)
        batch_op.alter_column("category", existing_type=sa.String(255), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("bank_transaction_split_lines") as batch_op:
        batch_op.alter_column("category", existing_type=sa.String(255), nullable=False)
        batch_op.drop_column("rate")
        batch_op.drop_column("qty")
        batch_op.drop_column("item_name")
        batch_op.drop_column("item_id")
        batch_op.drop_column("line_type")
