"""add description column to community_groups

Captures an optional description for "Create new group" suggestions so it can be
shown in the "Pending groups" panel.

Revision ID: cgdesc_001
Revises: chadm_001
Create Date: 2026-06-16 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cgdesc_001"
down_revision: Union[str, None] = "chadm_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "community_groups",
        sa.Column("description", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("community_groups", "description")
