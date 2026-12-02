"""add poll launch state to survey_meeting_links

Revision ID: add_poll_launch_state_001
Revises: add_meeting_original_host_001
Create Date: 2026-05-07 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_poll_launch_state_001"
down_revision: Union[str, None] = "add_meeting_original_host_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "survey_meeting_links",
        sa.Column("ended_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("survey_meeting_links", "ended_at")
