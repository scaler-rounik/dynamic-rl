"""add_recording_transcript_overrides

Revision ID: tx_overrides_001
Revises: lesson_seeds_002
Create Date: 2026-05-05 16:00:00.000000

Adds a JSON column on `recordings` for per-segment transcript text edits
made from the playback page. The on-disk VTT remains the source of cue
timings; this column only holds user-supplied body overrides keyed by
segment index ({"3": "edited text", "7": "..."}). The playback endpoint
merges overrides over the parsed VTT before returning segments.

Stored as TEXT (SQLite has no JSON type) and parsed in the API layer.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "tx_overrides_001"
down_revision: Union[str, None] = "lesson_seeds_002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("recordings") as batch:
        batch.add_column(
            sa.Column("transcript_overrides", sa.Text(), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("recordings") as batch:
        batch.drop_column("transcript_overrides")
