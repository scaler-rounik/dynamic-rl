"""add_meeting_reactions

Revision ID: add_meeting_reactions_001
Revises: add_meeting_original_host_001
Create Date: 2026-05-07 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_meeting_reactions_001"
down_revision: Union[str, None] = "add_meeting_original_host_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "meeting_reactions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "participant_id",
            sa.Integer(),
            sa.ForeignKey("meeting_participants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sender_name", sa.String(length=255), nullable=False),
        sa.Column("emoji", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_meeting_reactions_meeting_id",
        "meeting_reactions",
        ["meeting_id"],
    )
    op.create_index(
        "ix_meeting_reactions_created_at",
        "meeting_reactions",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_meeting_reactions_created_at", table_name="meeting_reactions")
    op.drop_index("ix_meeting_reactions_meeting_id", table_name="meeting_reactions")
    op.drop_table("meeting_reactions")
