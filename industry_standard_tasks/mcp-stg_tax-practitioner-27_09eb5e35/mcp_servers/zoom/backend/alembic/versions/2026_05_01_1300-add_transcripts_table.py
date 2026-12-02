"""add_transcripts_table

Revision ID: add_transcripts_001
Revises: seed_more_tx_001
Create Date: 2026-05-01 13:00:00.000000

Introduces dedicated `transcripts` and `transcript_shares` tables so
standalone transcripts no longer have to ride on the `recordings` table
as transcript-only rows.

Migrates the 10 seeded `rec-tx-*` recordings (plus any companion
`recording_shares` rows) into the new tables, then deletes them from the
recordings tables so Cloud / Shared with me return only real video
recordings.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision: str = "add_transcripts_001"
down_revision: Union[str, None] = "seed_more_tx_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "transcripts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("uuid", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "host_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("topic", sa.String(255), nullable=False),
        sa.Column("start_time", sa.DateTime(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("download_url", sa.String(1024), nullable=True),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("generated_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )

    op.create_table(
        "transcript_shares",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "transcript_id",
            sa.Integer(),
            sa.ForeignKey("transcripts.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("shared_with_email", sa.String(255), nullable=True),
        sa.Column(
            "shared_with_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column("permission", sa.String(16), nullable=False, server_default="view"),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    conn = op.get_bind()

    # Move every recording whose UUID starts with `rec-tx-` (the standalone
    # transcript-only fixtures) into the new `transcripts` table. Real video
    # recordings stay where they are.
    rows = conn.execute(
        text(
            """
            SELECT id, uuid, meeting_id, host_id, topic, start_time,
                   duration_seconds, total_size_bytes, created_at, updated_at
            FROM recordings
            WHERE uuid LIKE 'rec-tx-%'
              AND deleted_at IS NULL
            """
        )
    ).fetchall()

    for r in rows:
        # Repoint the download URL at the new standalone-transcript route
        # so the response shape matches the new data model.
        download_url = f"/api/v1/recordings/transcripts/{r.uuid}/download"

        result = conn.execute(
            text(
                """
                INSERT INTO transcripts (
                    uuid, meeting_id, host_id, topic, start_time,
                    duration_seconds, file_size_bytes, download_url,
                    language, generated_at, created_at, updated_at
                ) VALUES (
                    :uuid, :meeting, :host, :topic, :start,
                    :dur, :size, :url,
                    'en', :start, :created, :updated
                )
                """
            ),
            {
                "uuid": r.uuid,
                "meeting": r.meeting_id,
                "host": r.host_id,
                "topic": r.topic,
                "start": r.start_time,
                "dur": r.duration_seconds,
                "size": r.total_size_bytes,
                "url": download_url,
                "created": r.created_at,
                "updated": r.updated_at,
            },
        )
        new_transcript_id = result.lastrowid

        # Carry over any recording_shares rows pointing at this transcript-
        # only recording into transcript_shares so recipients keep visibility.
        share_rows = conn.execute(
            text(
                """
                SELECT shared_with_email, shared_with_user_id, permission,
                       expires_at, created_at
                FROM recording_shares
                WHERE recording_id = :rid
                """
            ),
            {"rid": r.id},
        ).fetchall()
        for s in share_rows:
            conn.execute(
                text(
                    """
                    INSERT INTO transcript_shares (
                        transcript_id, shared_with_email, shared_with_user_id,
                        permission, expires_at, created_at
                    ) VALUES (
                        :tid, :email, :user, :perm, :expires, :created
                    )
                    """
                ),
                {
                    "tid": new_transcript_id,
                    "email": s.shared_with_email,
                    "user": s.shared_with_user_id,
                    "perm": s.permission,
                    "expires": s.expires_at,
                    "created": s.created_at,
                },
            )

    # Now that the data is migrated, drop the originating rows from the
    # recordings stack. SQLite doesn't always honor ON DELETE CASCADE during
    # migrations (depends on whether the FK pragma is enabled on the alembic
    # connection), so explicitly clean up the dependent rows first.
    #
    # Use the same `deleted_at IS NULL` filter that scoped the SELECT above so
    # any soft-deleted rec-tx-* rows are left intact — those weren't migrated
    # into `transcripts`, and dropping them silently would lose data.
    conn.execute(
        text(
            """
            DELETE FROM recording_shares
            WHERE recording_id IN (
                SELECT id FROM recordings
                WHERE uuid LIKE 'rec-tx-%'
                  AND deleted_at IS NULL
            )
            """
        )
    )
    conn.execute(
        text(
            """
            DELETE FROM recording_files
            WHERE recording_id IN (
                SELECT id FROM recordings
                WHERE uuid LIKE 'rec-tx-%'
                  AND deleted_at IS NULL
            )
            """
        )
    )
    conn.execute(
        text(
            """
            DELETE FROM recordings
            WHERE uuid LIKE 'rec-tx-%'
              AND deleted_at IS NULL
            """
        )
    )


def downgrade() -> None:
    # This migration is intentionally irreversible.
    #
    # Standalone transcripts and `transcript_shares` rows created against the
    # new tables (after upgrade) cannot be safely round-tripped back into the
    # `recordings` / `recording_files` / `recording_shares` shape:
    #
    #   - The previous shape co-located transcripts with playable recordings,
    #     so any post-migration insert into `transcripts` has no corresponding
    #     `recordings.uuid` to reuse and would need to fabricate fake video
    #     metadata (storage_type, total_size_bytes, …) to fit the old schema.
    #   - `transcript_shares` rows reference `transcripts.id`, which won't map
    #     cleanly to a `recording_shares.recording_id` after we collapse the
    #     two sources back together.
    #
    # A half-working downgrade silently drops or corrupts that data; raising
    # explicitly forces a deliberate recovery path (restore from a backup or
    # write a follow-up migration that handles your specific dataset).
    raise NotImplementedError(
        "add_transcripts_001 is irreversible. Standalone transcripts created "
        "after this migration cannot be safely round-tripped back into the "
        "recordings tables. Restore from a pre-upgrade backup if you need to "
        "downgrade."
    )
