"""seed_more_transcripts

Revision ID: seed_more_tx_001
Revises: seed_transcripts_001
Create Date: 2026-05-01 12:00:00.000000

Inserts 10 additional cloud recordings whose only file is a transcript (vtt),
spread across April–May 2026 with realistic topics and varied hosts. Six are
owned by the default user (id=1) and four are owned by other employees with
a `recording_shares` row pointing to user 1, so the Transcripts tab shows a
realistic mix of own + shared transcripts.

Idempotent: re-running this migration leaves existing rows untouched.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_more_tx_001"
down_revision: Union[str, None] = "seed_transcripts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (uuid, topic, start_time, duration_seconds, host_email, shared_with_default_user)
# - host_email=None means the default user (id=1) owns the recording.
# - shared_with_default_user is only meaningful when host_email is not None;
#   it controls whether a recording_shares row is inserted.
_RECORDINGS = [
    ("rec-tx-001", "Q2 Product Roadmap Review",      "2026-04-02 10:00:00", 240, None,                          False),
    ("rec-tx-002", "1:1 with Manager - Career Goals", "2026-04-05 15:30:00", 215, "michael.brown@example.com",    True),
    ("rec-tx-003", "Design Review - Dashboard",      "2026-04-09 11:15:00", 282, None,                          False),
    ("rec-tx-004", "Customer Discovery - Acme Corp", "2026-04-14 09:00:00", 287, "robert.wilson@example.com",    True),
    ("rec-tx-005", "Engineering All-Hands",          "2026-04-17 16:00:00", 270, None,                          False),
    ("rec-tx-006", "Sprint Planning - Sprint 24",    "2026-04-21 10:30:00", 261, "jessica.miller@example.com",   True),
    ("rec-tx-007", "New Hire Onboarding",            "2026-04-24 14:00:00", 270, "amanda.thomas@example.com",    True),
    ("rec-tx-008", "Incident Retro - DB Outage",     "2026-04-28 13:00:00", 280, None,                          False),
    ("rec-tx-009", "Search Rollout Sync",            "2026-04-30 17:00:00", 240, None,                          False),
    ("rec-tx-010", "Q1 Business Review",             "2026-05-01 09:30:00", 285, None,                          False),
]


def upgrade() -> None:
    conn = op.get_bind()

    for uuid, topic, start_time, duration, host_email, shared in _RECORDINGS:
        if host_email is None:
            host_id = 1
        else:
            host_id = conn.execute(
                text("SELECT id FROM users WHERE email = :email"),
                {"email": host_email},
            ).scalar()
            if host_id is None:
                raise RuntimeError(
                    f"seed_more_tx_001: cannot seed transcript {uuid!r} "
                    f"({topic!r}) — required host user {host_email!r} is "
                    "missing. Run seed_employees_001 first."
                )

        # Transcript-only recording: total_size_bytes is just the transcript
        # size since there's no mp4/m4a backing it.
        transcript_size = 1024

        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO recordings (
                    uuid, meeting_id, host_id, topic, storage_type,
                    start_time, duration_seconds, total_size_bytes,
                    share_url, password, has_transcript, in_trash,
                    created_at, updated_at
                ) VALUES (
                    :uuid, NULL, :host, :topic, 'cloud',
                    :start, :dur, :size,
                    NULL, NULL, 1, 0,
                    :start, :start
                )
                """
            ),
            {
                "uuid": uuid,
                "host": host_id,
                "topic": topic,
                "start": start_time,
                "dur": duration,
                "size": transcript_size,
            },
        )

        rec_id = conn.execute(
            text("SELECT id FROM recordings WHERE uuid = :uuid"),
            {"uuid": uuid},
        ).scalar()
        if rec_id is None:
            raise RuntimeError(
                f"seed_more_tx_001: failed to read back recording row for "
                f"{uuid!r} ({topic!r}) immediately after INSERT — the "
                "recordings table may be in an inconsistent state."
            )

        # Insert the vtt recording_file row only if it isn't already there
        # (re-run safety; the recordings INSERT is idempotent so this stays
        # in sync).
        existing = conn.execute(
            text(
                "SELECT 1 FROM recording_files WHERE recording_id = :rid AND file_type = 'vtt'"
            ),
            {"rid": rec_id},
        ).scalar()
        if not existing:
            conn.execute(
                text(
                    """
                    INSERT INTO recording_files (
                        recording_id, file_type, file_extension, file_size_bytes,
                        download_url, play_url, recording_type, status,
                        in_trash, created_at
                    ) VALUES (
                        :rid, 'vtt', 'vtt', :size,
                        :url, NULL, 'audio_transcript', 'completed',
                        0, :created
                    )
                    """
                ),
                {
                    "rid": rec_id,
                    "size": transcript_size,
                    "url": f"/api/v1/recordings/{uuid}/transcript",
                    "created": start_time,
                },
            )

        if shared:
            existing_share = conn.execute(
                text(
                    "SELECT 1 FROM recording_shares WHERE recording_id = :rid AND shared_with_user_id = 1"
                ),
                {"rid": rec_id},
            ).scalar()
            if not existing_share:
                conn.execute(
                    text(
                        """
                        INSERT INTO recording_shares (
                            recording_id, shared_with_email, shared_with_user_id,
                            permission, expires_at
                        ) VALUES (
                            :rid, NULL, 1, 'view', NULL
                        )
                        """
                    ),
                    {"rid": rec_id},
                )


def downgrade() -> None:
    conn = op.get_bind()
    uuids = [r[0] for r in _RECORDINGS]
    placeholders = ",".join(f":u{i}" for i in range(len(uuids)))
    params = {f"u{i}": u for i, u in enumerate(uuids)}

    conn.execute(
        text(
            f"""
            DELETE FROM recording_shares
            WHERE recording_id IN (SELECT id FROM recordings WHERE uuid IN ({placeholders}))
            """
        ),
        params,
    )
    conn.execute(
        text(
            f"""
            DELETE FROM recording_files
            WHERE recording_id IN (SELECT id FROM recordings WHERE uuid IN ({placeholders}))
            """
        ),
        params,
    )
    conn.execute(
        text(f"DELETE FROM recordings WHERE uuid IN ({placeholders})"),
        params,
    )
