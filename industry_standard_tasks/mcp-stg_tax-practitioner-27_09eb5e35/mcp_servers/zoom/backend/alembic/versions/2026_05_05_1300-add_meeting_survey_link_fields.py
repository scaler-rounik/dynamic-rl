"""add show_in_browser to survey_meeting_links

Revision ID: meeting_survey_001
Revises: add_chat_msgs_001
Create Date: 2026-05-05 13:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "meeting_survey_001"
down_revision: Union[str, None] = "add_chat_msgs_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("survey_meeting_links") as batch:
        batch.add_column(
            sa.Column(
                "show_in_browser",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("survey_meeting_links") as batch:
        batch.drop_column("show_in_browser")
