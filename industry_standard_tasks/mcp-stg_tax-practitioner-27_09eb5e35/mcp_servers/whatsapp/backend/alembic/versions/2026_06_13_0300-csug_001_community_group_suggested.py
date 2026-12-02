"""add is_suggested flag to community_groups

Adds a boolean ``is_suggested`` column so a group a member proposes for a
community (via "Add existing group") can sit in the "Groups you suggested"
bucket pending admin approval, instead of immediately joining the community.

Revision ID: csug_001
Revises: imp_001
Create Date: 2026-06-13 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "csug_001"
down_revision: Union[str, None] = "imp_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "community_groups",
        sa.Column(
            "is_suggested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("community_groups", "is_suggested")
