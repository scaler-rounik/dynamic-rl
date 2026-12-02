"""add_recording_chat_messages

Revision ID: add_chat_msgs_001
Revises: 8b103780535f
Create Date: 2026-05-05 12:00:00.000000

Promotes the in-meeting chat log from a `chat.json` sidecar file to a real
`recording_chat_messages` table so the playback panel reads from the same
data store as the rest of the recording surface. Seeds the rows that were
previously hardcoded for rec-001.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_chat_msgs_001"
down_revision: Union[str, None] = "8b103780535f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_REC001_MESSAGES = [
    {
        "sender_name": "Harsh Kumar",
        "sender_initials": "HK",
        "sender_color": "#7e3bd0",
        "timestamp_label": "02:10",
        "sent_at_seconds": 130,
        "body": "tere jaise nhi hu",
    },
    {
        "sender_name": "Ajay yadav 123",
        "sender_initials": "A",
        "sender_color": "#e0511c",
        "timestamp_label": "02:16",
        "sent_at_seconds": 136,
        "body": "koi baat nhi",
    },
]


def upgrade() -> None:
    op.create_table(
        "recording_chat_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "recording_id",
            sa.Integer(),
            sa.ForeignKey("recordings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sender_name", sa.String(length=255), nullable=False),
        sa.Column("sender_initials", sa.String(length=8), nullable=False),
        sa.Column("sender_color", sa.String(length=16), nullable=False),
        sa.Column("timestamp_label", sa.String(length=16), nullable=False),
        sa.Column(
            "sent_at_seconds", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_recording_chat_messages_recording_id",
        "recording_chat_messages",
        ["recording_id"],
    )

    # Seed the rec-001 messages that previously lived in `chat.json`.
    conn = op.get_bind()
    rec_id = conn.execute(
        sa.text("SELECT id FROM recordings WHERE uuid = :uuid"),
        {"uuid": "rec-001"},
    ).scalar()
    if rec_id is not None:
        for msg in _REC001_MESSAGES:
            conn.execute(
                sa.text(
                    """
                    INSERT INTO recording_chat_messages (
                        recording_id, sender_name, sender_initials,
                        sender_color, timestamp_label, sent_at_seconds, body
                    ) VALUES (
                        :recording_id, :sender_name, :sender_initials,
                        :sender_color, :timestamp_label, :sent_at_seconds, :body
                    )
                    """
                ),
                {"recording_id": rec_id, **msg},
            )


def downgrade() -> None:
    op.drop_index(
        "ix_recording_chat_messages_recording_id",
        table_name="recording_chat_messages",
    )
    op.drop_table("recording_chat_messages")
