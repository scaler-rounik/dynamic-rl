"""user_preferences: add Settings → Notifications columns

Adds the columns backing the Settings → Notifications section: per-category
(messages / groups / status) show-notifications, show-reaction-notifications and
play-sound toggles, plus the three global toggles (show previews, outgoing
sounds, background sync). Defaults mirror WhatsApp Web (show/reactions OFF,
sound ON; show-previews ON, the rest OFF).

Revision ID: d9a3b2c1e4f6
Revises: c8f2a1b3d4e5
Create Date: 2026-06-11 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9a3b2c1e4f6"
down_revision: Union[str, Sequence[str], None] = "c8f2a1b3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (column name, server_default) — "1" = ON, "0" = OFF.
_COLUMNS: tuple[tuple[str, str], ...] = (
    ("notif_messages_show", "0"),
    ("notif_messages_reactions", "0"),
    ("notif_messages_sound", "1"),
    ("notif_groups_show", "0"),
    ("notif_groups_reactions", "0"),
    ("notif_groups_sound", "1"),
    ("notif_status_show", "0"),
    ("notif_status_reactions", "0"),
    ("notif_status_sound", "1"),
    ("notif_show_previews", "1"),
    ("notif_outgoing_sounds", "0"),
    ("notif_background_sync", "0"),
)


def upgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        for name, default in _COLUMNS:
            batch.add_column(
                sa.Column(
                    name,
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text(default),
                )
            )


def downgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        for name, _ in reversed(_COLUMNS):
            batch.drop_column(name)
