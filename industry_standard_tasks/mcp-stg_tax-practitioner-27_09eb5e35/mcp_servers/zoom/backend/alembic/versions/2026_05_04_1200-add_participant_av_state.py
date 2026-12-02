"""add_participant_av_state

Revision ID: add_participant_av_001
Revises: seed_trashed_001
Create Date: 2026-05-04 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_participant_av_001"
down_revision: Union[str, None] = "add_transcripts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meeting_participants",
        sa.Column("mic_on", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "meeting_participants",
        sa.Column("video_on", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("meeting_participants", "video_on")
    op.drop_column("meeting_participants", "mic_on")
