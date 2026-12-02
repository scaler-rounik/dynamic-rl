"""seed_shared_recording

Revision ID: seed_shared_rec_001
Revises: seed_trashed_001
Create Date: 2026-05-01 10:00:00.000000

Reassigns rec-002 to user 2 (John Smith) and inserts a recording_shares row
granting view permission to the default user (id=1) so the "Shared with me"
tab in the recordings page surfaces a real seeded recording.

Idempotent: re-running this migration will not duplicate the share row.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_shared_rec_001"
down_revision: Union[str, None] = "seed_trashed_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()

    # Look up user 2 (John Smith) — guaranteed to exist after seed_employees_001.
    other_host_id = conn.execute(
        text("SELECT id FROM users WHERE email = 'john.smith@example.com'")
    ).scalar()
    if other_host_id is None:
        raise RuntimeError(
            "seed_shared_rec_001: required seed user "
            "'john.smith@example.com' is missing — run seed_employees_001 first."
        )

    # Reassign rec-002's ownership so it's no longer the current user's own
    # cloud recording. The cloud tab keeps rec-001; the shared tab will pick
    # up rec-002 via the share row inserted below.
    conn.execute(
        text(
            "UPDATE recordings SET host_id = :host WHERE uuid = 'rec-002'"
        ),
        {"host": other_host_id},
    )

    rec_id = conn.execute(
        text("SELECT id FROM recordings WHERE uuid = 'rec-002'")
    ).scalar()
    if rec_id is None:
        raise RuntimeError(
            "seed_shared_rec_001: recording 'rec-002' is missing — "
            "run seed_recordings_001 first."
        )

    existing = conn.execute(
        text(
            "SELECT 1 FROM recording_shares WHERE recording_id = :rid AND shared_with_user_id = 1"
        ),
        {"rid": rec_id},
    ).scalar()
    if existing:
        return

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

    rec_id = conn.execute(
        text("SELECT id FROM recordings WHERE uuid = 'rec-002'")
    ).scalar()
    if rec_id is not None:
        conn.execute(
            text(
                "DELETE FROM recording_shares WHERE recording_id = :rid AND shared_with_user_id = 1"
            ),
            {"rid": rec_id},
        )

    # Restore original ownership.
    conn.execute(
        text("UPDATE recordings SET host_id = 1 WHERE uuid = 'rec-002'")
    )
