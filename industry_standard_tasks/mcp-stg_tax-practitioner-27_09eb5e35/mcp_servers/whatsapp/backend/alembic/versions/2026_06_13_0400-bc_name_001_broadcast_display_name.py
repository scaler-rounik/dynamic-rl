"""add nullable display name to broadcasts

Adds ``name`` (varchar 100, nullable) to ``broadcasts``. The Broadcast-details
panel renders ``Created on <date>`` by default; once the user picks "Rename
broadcast" from the kebab and edits the inline title, that text is persisted
to ``name`` so it survives reloads. ``audience_name`` continues to snapshot
the audience label as of send time and is unaffected.

Revision ID: bc_name_001
Revises: bc_metrics_001
Create Date: 2026-06-13 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_name_001"
down_revision: Union[str, None] = "bc_metrics_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "broadcasts",
        sa.Column("name", sa.String(length=100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("broadcasts", "name")
