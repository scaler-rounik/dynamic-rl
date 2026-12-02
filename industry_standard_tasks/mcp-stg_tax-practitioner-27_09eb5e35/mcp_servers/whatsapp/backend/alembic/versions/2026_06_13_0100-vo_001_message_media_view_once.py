"""add view_once flag to message_media

Adds a boolean ``view_once`` column to ``message_media`` so photo/video
messages sent with the composer's view-once toggle render as the compact
lock-and-label pill instead of the actual image.

Revision ID: vo_001
Revises: gme_001
Create Date: 2026-06-13 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "vo_001"
down_revision: Union[str, None] = "gme_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "message_media",
        sa.Column(
            "view_once",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("message_media", "view_once")
