"""seed_default_user_profile

Revision ID: seed_default_profile_001
Revises: add_msg_thread_001
Create Date: 2026-05-04 15:00:00.000000

Seeds licenses, linked accounts, and sessions for the default user (id=1)
so the /api/v1/users/me endpoint has data to render in the profile page.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_default_profile_001"
down_revision: Union[str, None] = "add_msg_thread_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_LICENSES: list[tuple[str, str, str | None]] = [
    ("Zoom Chat", "Enabled", None),
    ("Zoom Meetings", "Enabled", "100 participants"),
    ("Zoom Whiteboard", "Enabled", "3 editable boards with standard features"),
    ("Zoom Scheduler", "Enabled", None),
    ("Zoom Mail and Calendar", "Enabled", None),
    ("Zoom Clips Plus", "Enabled", None),
    ("AI Docs", "Enabled", None),
]

_SESSIONS: list[tuple[str, str, str, str, str, int]] = [
    # device_name, device_version, os, location, last_login_at (ISO), is_current
    (
        "Chrome",
        "Chrome 147.0",
        "macOS",
        "Los Angeles, California, United States",
        "2026-04-28 12:31:00",
        1,
    ),
    (
        "Chrome",
        "Chrome 147.0",
        "macOS",
        "Bengaluru, Karnataka, India",
        "2026-05-04 12:18:00",
        0,
    ),
    (
        "Chrome",
        "Chrome 147.0",
        "macOS",
        "Bengaluru, Karnataka, India",
        "2026-05-04 11:55:00",
        0,
    ),
    (
        "Chrome",
        "Chrome 147.0",
        "macOS",
        "Bengaluru, Karnataka, India",
        "2026-04-27 18:54:00",
        0,
    ),
]


def upgrade() -> None:
    op.execute(
        text(
            """
            INSERT OR IGNORE INTO user_linked_accounts (user_id, provider)
            VALUES (1, 'Google')
            """
        )
    )
    for product, status, capacity in _LICENSES:
        op.execute(
            text(
                """
                INSERT OR IGNORE INTO user_licenses (user_id, product, status, capacity)
                VALUES (1, :product, :status, :capacity)
                """
            ).bindparams(product=product, status=status, capacity=capacity)
        )
    for name, version, os_name, location, ts, is_current in _SESSIONS:
        op.execute(
            text(
                """
                INSERT INTO user_sessions (
                    user_id, device_name, device_version, os,
                    last_login_location, last_login_at, is_current
                ) VALUES (
                    1, :name, :version, :os, :location, :ts, :is_current
                )
                """
            ).bindparams(
                name=name,
                version=version,
                os=os_name,
                location=location,
                ts=ts,
                is_current=is_current,
            )
        )


def downgrade() -> None:
    op.execute(text("DELETE FROM user_sessions WHERE user_id = 1"))
    op.execute(text("DELETE FROM user_licenses WHERE user_id = 1"))
    op.execute(text("DELETE FROM user_linked_accounts WHERE user_id = 1"))
