"""add message_contacts table

Revision ID: 7d3c1ab95e62
Revises: 9c4e6a87f2db
Create Date: 2026-06-10 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7d3c1ab95e62"
down_revision: Union[str, Sequence[str], None] = "9c4e6a87f2db"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Contact-card envelope — one row per "contact" type message. Mirrors the
    # 1:1 message_polls / message_events layout. We store a snapshot of the
    # contact's display info at send time so the bubble keeps rendering even
    # if the contact is later renamed or removed from the address book.
    op.create_table(
        "message_contacts",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("contact_jid", sa.String(length=80), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("phone_e164", sa.String(length=32), nullable=True),
        sa.Column("profile_picture_url", sa.String(length=512), nullable=True),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
    )


def downgrade() -> None:
    op.drop_table("message_contacts")
