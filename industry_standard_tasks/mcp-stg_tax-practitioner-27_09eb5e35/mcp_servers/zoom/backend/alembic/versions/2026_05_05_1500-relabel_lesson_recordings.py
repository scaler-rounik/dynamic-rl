"""relabel_lesson_recordings

Revision ID: lesson_seeds_002
Revises: seed_rec_003_001
Create Date: 2026-05-05 15:00:00.000000

Replaces the Photosynthesis/Pythagoras placeholder topics on rec-001
and rec-002 with React/Async lectures so the demo recordings line up
with the Lumen Academy meetings ("Intro to React & JSX" and
"Async/Await & Fetch API"). Sizes/durations track the regenerated
videos under backend/uploads/recordings/.

The recording <-> meeting FK link is re-applied each `pnpm reset` by
the lumen seeder (see scripts/seeds/seed_lumen_academy.py
`_link_demo_recordings`), so we don't touch `meeting_id` here.

Idempotent: every UPDATE is keyed by uuid + file_type.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "lesson_seeds_002"
down_revision: Union[str, None] = "seed_rec_003_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_LESSONS = [
    {
        "uuid": "rec-001",
        "topic": "Intro to React & JSX",
        "duration_seconds": 32,
        "video_size": 679757,
        "transcript_size": 699,
    },
    {
        "uuid": "rec-002",
        "topic": "Async/Await & Fetch API",
        "duration_seconds": 31,
        "video_size": 626439,
        "transcript_size": 674,
    },
]


def upgrade() -> None:
    conn = op.get_bind()
    for lesson in _LESSONS:
        conn.execute(
            text(
                """
                UPDATE recordings
                SET topic = :topic,
                    duration_seconds = :duration,
                    total_size_bytes = :total
                WHERE uuid = :uuid
                """
            ),
            {
                "uuid": lesson["uuid"],
                "topic": lesson["topic"],
                "duration": lesson["duration_seconds"],
                "total": lesson["video_size"] + lesson["transcript_size"],
            },
        )

        rec_id = conn.execute(
            text("SELECT id FROM recordings WHERE uuid = :uuid"),
            {"uuid": lesson["uuid"]},
        ).scalar()
        if rec_id is None:
            continue

        conn.execute(
            text(
                """
                UPDATE recording_files
                SET file_size_bytes = :size
                WHERE recording_id = :rid AND file_type = 'mp4'
                """
            ),
            {"rid": rec_id, "size": lesson["video_size"]},
        )
        conn.execute(
            text(
                """
                UPDATE recording_files
                SET file_size_bytes = :size
                WHERE recording_id = :rid AND file_type = 'm4a'
                """
            ),
            {"rid": rec_id, "size": int(lesson["video_size"] * 0.7)},
        )
        conn.execute(
            text(
                """
                UPDATE recording_files
                SET file_size_bytes = :size
                WHERE recording_id = :rid AND file_type = 'vtt'
                """
            ),
            {"rid": rec_id, "size": lesson["transcript_size"]},
        )


def downgrade() -> None:
    # The previous topics were tied to placeholder video content that's no
    # longer on disk; restoring them would mislead the UI more than help.
    pass
