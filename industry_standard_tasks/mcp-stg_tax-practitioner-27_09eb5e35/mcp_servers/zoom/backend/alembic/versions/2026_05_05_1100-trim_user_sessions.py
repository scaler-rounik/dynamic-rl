"""trim_user_sessions

Revision ID: trim_sessions_001
Revises: seed_host_key_001
Create Date: 2026-05-05 11:00:00.000000

The previous seed inserted four login sessions for user 1 to populate the
"Where you're logged in" table. The profile page should reflect a single
current device, so this migration trims user 1 down to just the most
recent session and marks it as current.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "trim_sessions_001"
down_revision: Union[str, None] = "seed_host_key_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Keep only the most recent session for user 1; delete the rest.
    op.execute(
        text(
            """
            DELETE FROM user_sessions
            WHERE user_id = 1
              AND id NOT IN (
                SELECT id FROM user_sessions
                WHERE user_id = 1
                ORDER BY last_login_at DESC, id DESC
                LIMIT 1
              )
            """
        )
    )
    op.execute(
        text("UPDATE user_sessions SET is_current = 1 WHERE user_id = 1")
    )


def downgrade() -> None:
    # No-op: re-creating the previously-seeded sessions is not useful.
    pass
