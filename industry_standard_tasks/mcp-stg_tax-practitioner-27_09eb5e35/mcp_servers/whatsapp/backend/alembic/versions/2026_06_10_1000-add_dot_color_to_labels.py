"""add dot_color column to labels

Revision ID: b7f2d8e4a1c5
Revises: a8f3c2e91d44
Create Date: 2026-06-10 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7f2d8e4a1c5"
down_revision: Union[str, None] = "a8f3c2e91d44"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("labels", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "dot_color",
                sa.String(length=9),
                nullable=False,
                server_default="#90a841",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("labels", schema=None) as batch_op:
        batch_op.drop_column("dot_color")
