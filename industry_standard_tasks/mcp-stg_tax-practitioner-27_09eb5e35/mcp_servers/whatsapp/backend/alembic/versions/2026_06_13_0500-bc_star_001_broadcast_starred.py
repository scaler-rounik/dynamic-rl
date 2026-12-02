"""add starred_at to broadcasts

Lets the audience-conversation view star/unstar campaigns and surface them in
the global Starred messages sidebar alongside regular per-recipient messages.

Revision ID: bc_star_001
Revises: 4aca41e4ee04
Create Date: 2026-06-13 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_star_001"
down_revision: Union[str, None] = "4aca41e4ee04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("broadcasts", sa.Column("starred_at", sa.DateTime(), nullable=True))
    op.create_index(
        "ix_broadcasts_starred_at", "broadcasts", ["starred_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_broadcasts_starred_at", table_name="broadcasts")
    op.drop_column("broadcasts", "starred_at")
