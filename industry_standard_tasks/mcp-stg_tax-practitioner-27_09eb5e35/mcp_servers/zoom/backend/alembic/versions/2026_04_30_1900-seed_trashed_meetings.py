"""seed_trashed_meetings

Revision ID: seed_trashed_001
Revises: add_audio_interp_001
Create Date: 2026-04-30 19:00:00.000000

Inserts a few sample meetings into the recently-deleted trashcan
(deleted_at populated). Idempotent via INSERT OR IGNORE.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_trashed_001"
down_revision: Union[str, None] = "add_audio_interp_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (meeting_id, topic, start_time, duration, passcode, deleted_at,
#  is_recurring, recurrence_rule)
_NOW = "2026-04-30 12:00:00"

_TRASHED = [
    (
        "96629881286",
        "recurring meeting check",
        "2026-04-29 14:30:00",
        45,
        "Rcr123",
        "2026-04-30 11:00:00",  # 6 days remaining (deleted ~1 day ago)
        1,
        '{"type":"Daily","interval":2,"endType":"byDate","endDate":"05/18/2026","endAfter":null,"skippedDates":[]}',
    ),
    (
        "52716089264",
        "Sprint Planning - Sprint 15",
        "2026-05-01 09:30:00",
        60,
        "Sp15Aa",
        "2026-04-30 09:00:00",  # ~7 days remaining (deleted today)
        0,
        None,
    ),
    (
        "48273916052",
        "Quarterly Business Review",
        "2026-05-08 16:00:00",
        90,
        "QbrZ02",
        "2026-04-26 10:00:00",  # ~3 days remaining (deleted ~4 days ago)
        0,
        None,
    ),
    (
        "13948271650",
        "1:1 with Manager",
        "2026-05-06 11:00:00",
        30,
        "OneToOne",
        "2026-04-25 08:30:00",  # ~2 days remaining
        1,
        '{"type":"Weekly","interval":1,"endType":"afterCount","endDate":null,"endAfter":12,"skippedDates":[]}',
    ),
]


def upgrade() -> None:
    conn = op.get_bind()
    for meeting_id, topic, start_time, duration, passcode, deleted_at, is_recurring, recurrence_rule in _TRASHED:
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO meetings (
                    meeting_id, host_id, topic, type, status,
                    start_time, duration_minutes, time_zone,
                    passcode, join_url, invite_link,
                    host_video_on, participant_video_on,
                    my_notes_share, meeting_chat_continuous,
                    is_recurring, recurrence_rule,
                    waiting_room, require_authentication,
                    auto_recording, join_before_host, mute_upon_entry,
                    approval_type, is_pmi,
                    ai_auto_start, ai_auto_start_questions, ai_auto_start_summary,
                    ai_summary_template, created_at, updated_at, deleted_at
                ) VALUES (
                    :mid, 1, :topic, 'scheduled', 'waiting',
                    :start, :dur, '(GMT-08:00) Pacific Time (US and Canada)',
                    :pwd, :join_url, :invite_link,
                    1, 1, 1, 1,
                    :rec, :rec_rule,
                    1, 0, 'none', 0, 0, 2, 0,
                    0, 0, 0, 'general_template',
                    '2026-04-20 08:00:00', '2026-04-20 08:00:00', :deleted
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
                "rec": is_recurring,
                "rec_rule": recurrence_rule,
                "deleted": deleted_at,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    ids = [m[0] for m in _TRASHED]
    placeholders = ",".join(f":m{i}" for i in range(len(ids)))
    params = {f"m{i}": mid for i, mid in enumerate(ids)}
    conn.execute(
        text(f"DELETE FROM meetings WHERE meeting_id IN ({placeholders})"),
        params,
    )
