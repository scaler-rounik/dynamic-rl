"""seed_extra_meetings

Revision ID: seed_extra_meetings_001
Revises: seed_summaries_001
Create Date: 2026-04-28 14:10:00.000000

Adds 10 more meetings (past and upcoming) for a richer meetings list.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_extra_meetings_001"
down_revision: Union[str, None] = "seed_summaries_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (meeting_id, topic, start_time, duration_minutes, passcode)
_MEETINGS = [
    # --- Past ---
    ("38172645920", "Backend Architecture Review",      "2026-04-26 11:00:00", 60,  "Ba1Def"),
    ("29061534819", "1:1 with Engineering Manager",     "2026-04-25 14:00:00", 30,  "Em2Ghi"),
    ("17950423708", "UX Research Readout",              "2026-04-23 10:00:00", 45,  "Ux3Jkl"),
    ("86049312597", "Incident Post-mortem",             "2026-04-22 17:00:00", 60,  "Ip4Mno"),
    ("74938201486", "Vendor Evaluation: Auth Provider", "2026-04-18 13:00:00", 90,  "Ve5Pqr"),
    ("63827190375", "All Hands Meeting",                "2026-04-16 12:00:00", 60,  "Ah6Stu"),
    # --- Upcoming ---
    ("52716089264", "Sprint Planning - Sprint 15",      "2026-05-01 09:30:00", 120, "Sp7Vwx"),
    ("41605978153", "Investor Update Call",             "2026-05-06 15:00:00", 60,  "Iu8Yza"),
    ("30594867042", "Cross-Team Dependencies Sync",    "2026-05-08 10:00:00", 45,  "Ct9Bcd"),
    ("19483756931", "Annual Performance Reviews Kickoff", "2026-05-15 11:00:00", 90, "Pr0Efg"),
]

_INVITEES = [
    ("38172645920", "james.jackson@example.com",  "James Jackson"),
    ("38172645920", "david.anderson@example.com",     "David Anderson"),
    ("29061534819", "sarah.johnson@example.com",  "Sarah Johnson"),
    ("17950423708", "emily.davis@example.com",  "Emily Davis"),
    ("17950423708", "sarah.johnson@example.com",  "Sarah Johnson"),
    ("86049312597", "james.jackson@example.com",  "James Jackson"),
    ("86049312597", "david.anderson@example.com",     "David Anderson"),
    ("86049312597", "emily.davis@example.com",  "Emily Davis"),
    ("74938201486", "david.anderson@example.com",     "David Anderson"),
    ("63827190375", "james.jackson@example.com",  "James Jackson"),
    ("63827190375", "sarah.johnson@example.com",  "Sarah Johnson"),
    ("63827190375", "emily.davis@example.com",  "Emily Davis"),
    ("63827190375", "david.anderson@example.com",     "David Anderson"),
    ("52716089264", "james.jackson@example.com",  "James Jackson"),
    ("52716089264", "emily.davis@example.com",  "Emily Davis"),
    ("52716089264", "david.anderson@example.com",     "David Anderson"),
    ("41605978153", "sarah.johnson@example.com",  "Sarah Johnson"),
    ("30594867042", "james.jackson@example.com",  "James Jackson"),
    ("30594867042", "emily.davis@example.com",  "Emily Davis"),
    ("19483756931", "sarah.johnson@example.com",  "Sarah Johnson"),
    ("19483756931", "david.anderson@example.com",     "David Anderson"),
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
            text(
                "DELETE FROM meeting_invitees WHERE meeting_id = "
                "(SELECT id FROM meetings WHERE meeting_id = :mid)"
            ),
            {"mid": mid},
        )
        conn.execute(
            text("DELETE FROM meetings WHERE meeting_id = :mid"),
            {"mid": mid},
        )
