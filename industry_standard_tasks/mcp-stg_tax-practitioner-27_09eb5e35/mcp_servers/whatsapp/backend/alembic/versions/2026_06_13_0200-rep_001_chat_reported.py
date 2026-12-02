"""add reported flag to chats

Adds a boolean ``reported`` column to ``chats`` so the "Report this group to
WhatsApp?" / "Report <contact>?" flows can flip a persistent bit on the chat
row when the user confirms the report.

Revision ID: rep_001
Revises: vo_001
Create Date: 2026-06-13 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "rep_001"
down_revision: Union[str, None] = "vo_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chats",
        sa.Column(
            "reported",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("chats", "reported")
