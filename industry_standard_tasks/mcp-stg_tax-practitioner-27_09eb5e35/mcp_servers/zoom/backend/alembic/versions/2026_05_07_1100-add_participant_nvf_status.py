"""add_participant_nvf_status

Revision ID: add_participant_nvf_status_001
Revises: add_meeting_reactions_001
Create Date: 2026-05-07 11:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_participant_nvf_status_001"
down_revision: Union[str, None] = "add_meeting_reactions_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meeting_participants",
        sa.Column("nvf_status", sa.String(length=16), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("meeting_participants", "nvf_status")
