"""add poll tables (message_polls, poll_options, poll_votes)

Revision ID: c4d9f1a2e308
Revises: b7f2d8e4a1c5
Create Date: 2026-06-10 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4d9f1a2e308"
# Merge migration — joins the two pre-existing heads (dot_color labels and
# business_type landline) and adds the poll tables in one step.
down_revision: Union[str, Sequence[str], None] = ("b7f2d8e4a1c5", "2b78d3e4cdbc")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Poll envelope — one row per "poll" type message.
    op.create_table(
        "message_polls",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "allow_multiple",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
    )

    # Per-option rows — preserves insertion order via `idx`.
    op.create_table(
        "poll_options",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("message_id", sa.String(length=64), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["message_polls.message_id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_poll_options_message", "poll_options", ["message_id"]
    )

    # Vote ledger — composite PK keeps a single voter from double-voting on
    # the same option. Single-vs-multi-select rules are enforced application-
    # side at write time.
    op.create_table(
        "poll_votes",
        sa.Column("option_id", sa.String(length=64), primary_key=True),
        sa.Column("voter_jid", sa.String(length=80), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["option_id"], ["poll_options.id"], ondelete="CASCADE"
        ),
    )


def downgrade() -> None:
    op.drop_table("poll_votes")
    op.drop_index("ix_poll_options_message", table_name="poll_options")
    op.drop_table("poll_options")
    op.drop_table("message_polls")
