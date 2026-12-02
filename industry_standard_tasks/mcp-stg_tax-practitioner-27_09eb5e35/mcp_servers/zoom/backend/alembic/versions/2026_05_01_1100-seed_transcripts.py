"""seed_transcripts

Revision ID: seed_transcripts_001
Revises: seed_shared_rec_001
Create Date: 2026-05-01 11:00:00.000000

Marks the seeded recordings as having transcripts and wires up the existing
`vtt` recording_files rows to point at the transcript download endpoint so
the Transcripts tab on the recordings page surfaces real entries.

Idempotent: re-running this migration only updates existing rows.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_transcripts_001"
down_revision: Union[str, None] = "seed_shared_rec_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TRANSCRIPT_RECORDINGS = ["rec-001", "rec-002"]


def upgrade() -> None:
    conn = op.get_bind()

    # Flip has_transcript on the seeded recordings so they show on the
    # Transcripts tab and the transcript-search filter behaves correctly.
    for uuid in _TRANSCRIPT_RECORDINGS:
        conn.execute(
            text("UPDATE recordings SET has_transcript = 1 WHERE uuid = :uuid"),
            {"uuid": uuid},
        )

        # Point the existing vtt recording_file row at the transcript download
        # endpoint (`/api/v1/recordings/<uuid>/transcript`). The earlier
        # seed left download_url/play_url null because the endpoint didn't
        # exist yet.
        conn.execute(
            text(
                """
                UPDATE recording_files
                SET download_url = :url
                WHERE file_type = 'vtt'
                  AND recording_id = (SELECT id FROM recordings WHERE uuid = :uuid)
                """
            ),
            {"url": f"/api/v1/recordings/{uuid}/transcript", "uuid": uuid},
        )


def downgrade() -> None:
    conn = op.get_bind()
    for uuid in _TRANSCRIPT_RECORDINGS:
        conn.execute(
            text("UPDATE recordings SET has_transcript = 0 WHERE uuid = :uuid"),
            {"uuid": uuid},
        )
        conn.execute(
            text(
                """
                UPDATE recording_files
                SET download_url = NULL
                WHERE file_type = 'vtt'
                  AND recording_id = (SELECT id FROM recordings WHERE uuid = :uuid)
                """
            ),
            {"uuid": uuid},
        )
