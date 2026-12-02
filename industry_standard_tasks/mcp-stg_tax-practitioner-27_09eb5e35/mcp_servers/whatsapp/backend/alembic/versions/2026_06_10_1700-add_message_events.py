"""add message_events table

Revision ID: e2a7c91f4b03
Revises: c4d9f1a2e308
Create Date: 2026-06-10 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2a7c91f4b03"
down_revision: Union[str, Sequence[str], None] = "c4d9f1a2e308"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Event envelope — one row per "event" type message. Mirrors the 1:1
    # message_polls layout. RSVP/attendee tracking is intentionally deferred.
    op.create_table(
        "message_events",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column(
            "call_link",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
    )


def downgrade() -> None:
    op.drop_table("message_events")
