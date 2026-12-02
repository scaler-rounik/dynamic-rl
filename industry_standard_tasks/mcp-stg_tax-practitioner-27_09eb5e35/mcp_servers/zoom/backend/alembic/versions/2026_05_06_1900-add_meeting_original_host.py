"""add_meeting_original_host

Revision ID: add_meeting_original_host_001
Revises: add_participant_pinned_001
Create Date: 2026-05-06 19:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_meeting_original_host_001"
down_revision: Union[str, None] = "add_participant_pinned_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column("original_host_id", sa.Integer(), nullable=True),
    )
    # Existing rows: original = current host (no transfer has happened yet).
    op.execute("UPDATE meetings SET original_host_id = host_id WHERE original_host_id IS NULL")


def downgrade() -> None:
    op.drop_column("meetings", "original_host_id")
