"""user_preferences: add full Privacy-settings columns

Adds the columns backing the Settings → Privacy section:
online audience, the four "contacts_except" exclusion lists, the default
disappearing-messages timer, app-lock, and the two Advanced toggles.

Revision ID: c7e1a9d4f3b2
Revises: b2d3f4a5c6e7
Create Date: 2026-06-11 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7e1a9d4f3b2"
down_revision: Union[str, Sequence[str], None] = "b2d3f4a5c6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.add_column(
            sa.Column(
                "privacy_online",
                sa.String(length=20),
                nullable=False,
                server_default="everyone",
            )
        )
        batch.add_column(
            sa.Column(
                "privacy_last_seen_excluded",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            )
        )
        batch.add_column(
            sa.Column(
                "privacy_profile_photo_excluded",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            )
        )
        batch.add_column(
            sa.Column(
                "privacy_about_excluded",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            )
        )
        batch.add_column(
            sa.Column(
                "privacy_groups_excluded",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            )
        )
        batch.add_column(
            sa.Column(
                "default_message_timer",
                sa.String(length=8),
                nullable=False,
                server_default="off",
            )
        )
        batch.add_column(
            sa.Column(
                "app_lock_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(
            sa.Column(
                "block_unknown_messages",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(
            sa.Column(
                "disable_link_previews",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.drop_column("disable_link_previews")
        batch.drop_column("block_unknown_messages")
        batch.drop_column("app_lock_enabled")
        batch.drop_column("default_message_timer")
        batch.drop_column("privacy_groups_excluded")
        batch.drop_column("privacy_about_excluded")
        batch.drop_column("privacy_profile_photo_excluded")
        batch.drop_column("privacy_last_seen_excluded")
        batch.drop_column("privacy_online")
