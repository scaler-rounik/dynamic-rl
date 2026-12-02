"""seed_more_meetings

Revision ID: seed_more_meetings_001
Revises: seed_meetings_001
Create Date: 2026-04-28 13:50:00.000000

Inserts 10 additional past meetings whose meeting_id strings match the
meeting_uuid values referenced in summaries 1 and 7-15.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_more_meetings_001"
down_revision: Union[str, None] = "seed_meetings_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (meeting_id, topic, start_time, duration_minutes, passcode)
_MEETINGS = [
    ("94332138032", "Ryan King's Zoom Meeting",      "2026-04-28 08:30:00", 60,  "Hk1Rst"),
    ("48291057364", "Design Review - Mobile App",       "2026-04-15 13:00:00", 45,  "Dr2Uvw"),
    ("39182064753", "Security Audit Debrief",           "2026-04-14 15:00:00", 60,  "Sa3Xyz"),
    ("27384910562", "Marketing & Product Sync",         "2026-04-11 10:30:00", 30,  "Mp4Abc"),
    ("19283746510", "Infrastructure Cost Review",       "2026-04-10 11:00:00", 45,  "Ic5Def"),
    ("93847261504", "Customer Feedback Session",        "2026-04-08 14:00:00", 50,  "Cf6Ghi"),
    ("84736251049", "Engineering Hiring Panel",         "2026-04-07 16:00:00", 40,  "Eh7Jkl"),
    ("75624819304", "API Integration Workshop",         "2026-04-04 10:00:00", 120, "Ai8Mno"),
    ("66513728403", "Data Privacy Compliance Review",   "2026-04-02 09:00:00", 90,  "Dp9Pqr"),
    ("57402836195", "Q1 Business Review",               "2026-03-31 14:00:00", 90,  "Qb0Stu"),
]

_INVITEES = [
    ("94332138032", "ryan.king@example.com",     "Ryan King"),
    ("94332138032", "matthew.thompson@example.com",      "Matthew Thompson"),
    ("48291057364", "sarah.johnson@example.com",    "Sarah Johnson"),
    ("48291057364", "emily.davis@example.com",    "Emily Davis"),
    ("39182064753", "james.jackson@example.com",    "James Jackson"),
    ("39182064753", "david.anderson@example.com",       "David Anderson"),
    ("27384910562", "emily.davis@example.com",    "Emily Davis"),
    ("19283746510", "david.anderson@example.com",       "David Anderson"),
    ("93847261504", "sarah.johnson@example.com",    "Sarah Johnson"),
    ("84736251049", "james.jackson@example.com",    "James Jackson"),
    ("75624819304", "emily.davis@example.com",    "Emily Davis"),
    ("75624819304", "david.anderson@example.com",       "David Anderson"),
    ("66513728403", "james.jackson@example.com",    "James Jackson"),
    ("57402836195", "sarah.johnson@example.com",    "Sarah Johnson"),
    ("57402836195", "emily.davis@example.com",    "Emily Davis"),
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
    for mid, *_ in _MEETINGS:
        conn.execute(
            text("DELETE FROM meetings WHERE meeting_id = :mid"),
            {"mid": mid},
        )
