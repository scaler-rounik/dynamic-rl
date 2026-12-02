"""add message_status_replies table

Snapshots the status (story) a reply message quotes, so the chat bubble can
render the "{author} · Status" quote (photo thumbnail / "Photo" or the status
text) the same way WhatsApp does — and keep rendering it after the status
expires.

Revision ID: msr_001
Revises: cmem_phone_001
Create Date: 2026-06-17 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "msr_001"
down_revision: Union[str, None] = "cmem_phone_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "message_status_replies",
        sa.Column("message_id", sa.String(length=64), nullable=False),
        sa.Column("status_id", sa.String(length=64), nullable=True),
        sa.Column("author_name", sa.String(length=255), nullable=False),
        sa.Column("status_type", sa.String(length=10), nullable=False),
        sa.Column("thumbnail_url", sa.String(length=2048), nullable=True),
        sa.Column("status_text", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("message_id"),
    )


def downgrade() -> None:
    op.drop_table("message_status_replies")
