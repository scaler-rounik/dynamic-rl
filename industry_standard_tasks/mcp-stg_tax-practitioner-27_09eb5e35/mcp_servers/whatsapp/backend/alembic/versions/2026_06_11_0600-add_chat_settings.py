"""user_preferences: add Chats-settings columns

Adds the columns backing the Settings → Chats section that weren't already
present: the "Add WhatsApp doodles" global toggle, media upload quality, and
the two inline toggles (spell check, replace text with emoji). Theme,
wallpaper_url, enter_to_send and the media auto-download flags already exist.

Revision ID: e1f2a3b4c5d6
Revises: d9a3b2c1e4f6
Create Date: 2026-06-11 06:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "d9a3b2c1e4f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.add_column(
            sa.Column(
                "wallpaper_doodles",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(
            sa.Column(
                "media_upload_quality",
                sa.String(length=10),
                nullable=False,
                server_default="standard",
            )
        )
        batch.add_column(
            sa.Column(
                "spell_check",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(
            sa.Column(
                "replace_text_with_emoji",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.drop_column("replace_text_with_emoji")
        batch.drop_column("spell_check")
        batch.drop_column("media_upload_quality")
        batch.drop_column("wallpaper_doodles")
