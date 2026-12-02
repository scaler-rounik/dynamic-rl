"""seed_meetings

Revision ID: seed_meetings_001
Revises: seed_default_user_001
Create Date: 2026-04-28 13:00:00.000000

Inserts sample upcoming and past meetings for the default host (id=1).
Idempotent via INSERT OR IGNORE on meeting_id unique constraint.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_meetings_001"
down_revision: Union[str, None] = "seed_default_user_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_MEETINGS = [
    # (meeting_id, topic, start_time, duration_minutes, passcode)
    # --- Upcoming ---
    ("91054723816", "Team Weekly Sync",             "2026-04-29 10:00:00", 30,  "Wk7Abc"),
    ("82947361058", "Q2 Planning Session",           "2026-05-05 09:00:00", 60,  "Abc123"),
    ("73861940527", "Product Demo - Client Review",  "2026-05-12 14:00:00", 45,  "Dm9Xyz"),
    # --- Past ---
    ("64829103756", "Sprint Retrospective",          "2026-04-20 11:00:00", 60,  "Spr456"),
    ("57394028163", "Onboarding - New Team Member",  "2026-04-15 15:30:00", 90,  "Onb789"),
]

_INVITEES = [
    # (meeting_id_str, email, name)
    ("91054723816", "james.jackson@example.com",   "James Jackson"),
    ("91054723816", "sarah.johnson@example.com",   "Sarah Johnson"),
    ("82947361058", "james.jackson@example.com",   "James Jackson"),
    ("82947361058", "emily.davis@example.com",   "Emily Davis"),
    ("82947361058", "david.anderson@example.com",      "David Anderson"),
    ("73861940527", "emily.davis@example.com",   "Emily Davis"),
    ("64829103756", "sarah.johnson@example.com",   "Sarah Johnson"),
    ("64829103756", "james.jackson@example.com",   "James Jackson"),
    ("57394028163", "david.anderson@example.com",      "David Anderson"),
]


def upgrade() -> None:
    conn = op.get_bind()
    for meeting_id, topic, start_time, duration, passcode in _MEETINGS:
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO meetings (
                    meeting_id, host_id, topic, type, status,
                    start_time, duration_minutes, time_zone,
                    passcode, join_url, invite_link,
                    host_video_on, participant_video_on,
                    my_notes_share, meeting_chat_continuous,
                    is_recurring, waiting_room, require_authentication,
                    auto_recording, join_before_host, mute_upon_entry,
                    approval_type, is_pmi,
                    ai_auto_start, ai_auto_start_questions, ai_auto_start_summary,
                    ai_summary_template, created_at, updated_at
                ) VALUES (
                    :mid, 1, :topic, 'scheduled', 'waiting',
                    :start, :dur, '(GMT-08:00) Pacific Time (US and Canada)',
                    :pwd, :join_url, :invite_link,
                    1, 1, 1, 1,
                    0, 1, 0, 'none', 0, 0, 2, 0,
                    0, 0, 0, 'general_template',
                    '2026-04-28 08:00:00', '2026-04-28 08:00:00'
                )
                """
            ),
            {
                "mid": meeting_id,
                "topic": topic,
                "start": start_time,
                "dur": duration,
                "pwd": passcode,
                "join_url": f"/j/{meeting_id}",
                "invite_link": f"/j/{meeting_id}?pwd={passcode}",
            },
        )

    for meeting_id_str, email, name in _INVITEES:
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO meeting_invitees (meeting_id, email, name, response, invited_at)
                SELECT id, :email, :name, 'pending', '2026-04-28 08:00:00'
                FROM meetings WHERE meeting_id = :mid
                """
            ),
            {"mid": meeting_id_str, "email": email, "name": name},
        )


def downgrade() -> None:
    conn = op.get_bind()
    meeting_ids = [m[0] for m in _MEETINGS]
    for mid in meeting_ids:
        conn.execute(
            text("DELETE FROM meetings WHERE meeting_id = :mid"),
            {"mid": mid},
        )
