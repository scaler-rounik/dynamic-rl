"""seed_rec_003

Revision ID: seed_rec_003_001
Revises: lesson_seeds_001
Create Date: 2026-05-05 14:00:00.000000

Inserts the third lesson recording (`rec-003` — "How to be a great software
engineer") owned by the default host. The on-disk video at
backend/uploads/recordings/rec-003/video.mp4 is shipped with the Docker
image, and the matching transcript was generated from the audio via
Whisper.

Idempotent: insert uses INSERT OR IGNORE on the unique uuid, and the
recording_files insert is guarded by a per-recording existence check.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_rec_003_001"
down_revision: Union[str, None] = "lesson_seeds_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_UUID = "rec-003"
_TOPIC = "How to be a great software engineer"
_START = "2026-05-04 11:00:00"
_DURATION = 75
_VIDEO_SIZE = 2101003
_TRANSCRIPT_SIZE = 2034


def upgrade() -> None:
    conn = op.get_bind()

    conn.execute(
        text(
            """
            INSERT OR IGNORE INTO recordings (
                uuid, meeting_id, host_id, topic, storage_type,
                start_time, duration_seconds, total_size_bytes,
                share_url, password, has_transcript, in_trash,
                created_at, updated_at
            ) VALUES (
                :uuid, NULL, 1, :topic, 'cloud',
                :start, :dur, :size,
                NULL, NULL, 1, 0,
                :start, :start
            )
            """
        ),
        {
            "uuid": _UUID,
            "topic": _TOPIC,
            "start": _START,
            "dur": _DURATION,
            "size": _VIDEO_SIZE + _TRANSCRIPT_SIZE,
        },
    )

    rec_id = conn.execute(
        text("SELECT id FROM recordings WHERE uuid = :uuid"), {"uuid": _UUID}
    ).scalar()
    if rec_id is None:
        return

    existing = conn.execute(
        text(
            "SELECT 1 FROM recording_files WHERE recording_id = :rid AND file_type = 'mp4'"
        ),
        {"rid": rec_id},
    ).scalar()
    if existing:
        return

    files = [
        (
            "mp4",
            "mp4",
            _VIDEO_SIZE,
            f"/api/v1/recordings/{_UUID}/download",
            f"/api/v1/recordings/{_UUID}/stream",
            "shared_screen_with_speaker_view",
        ),
        (
            "m4a",
            "m4a",
            int(_VIDEO_SIZE * 0.7),
            f"/api/v1/recordings/{_UUID}/download",
            f"/api/v1/recordings/{_UUID}/stream",
            "audio_only",
        ),
        (
            "vtt",
            "vtt",
            _TRANSCRIPT_SIZE,
            f"/api/v1/recordings/{_UUID}/transcript",
            None,
            "audio_transcript",
        ),
    ]
    for file_type, ext, fsize, dl_url, play_url, rec_type in files:
        conn.execute(
            text(
                """
                INSERT INTO recording_files (
                    recording_id, file_type, file_extension, file_size_bytes,
                    download_url, play_url, recording_type, status,
                    in_trash, created_at
                ) VALUES (
                    :rid, :ft, :ext, :fsize,
                    :dl, :play, :rec_type, 'completed',
                    0, :created
                )
                """
            ),
            {
                "rid": rec_id,
                "ft": file_type,
                "ext": ext,
                "fsize": fsize,
                "dl": dl_url,
                "play": play_url,
                "rec_type": rec_type,
                "created": _START,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    rec_id = conn.execute(
        text("SELECT id FROM recordings WHERE uuid = :uuid"), {"uuid": _UUID}
    ).scalar()
    if rec_id is None:
        return
    conn.execute(
        text("DELETE FROM recording_files WHERE recording_id = :rid"),
        {"rid": rec_id},
    )
    conn.execute(text("DELETE FROM recordings WHERE id = :rid"), {"rid": rec_id})
