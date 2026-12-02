"""add_participant_pinned

Revision ID: add_participant_pinned_001
Revises: 73d2a3bec1a9
Create Date: 2026-05-06 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_participant_pinned_001"
down_revision: Union[str, None] = "73d2a3bec1a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meeting_participants",
        sa.Column(
            "pinned",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("meeting_participants", "pinned")
