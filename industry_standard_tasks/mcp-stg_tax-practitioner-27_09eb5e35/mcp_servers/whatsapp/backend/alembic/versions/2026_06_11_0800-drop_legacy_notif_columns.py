"""user_preferences: drop legacy notification columns

The original ``notif_desktop`` / ``notif_preview`` / ``notif_sound`` flags were
superseded by the granular Settings → Notifications columns (``notif_messages_*``,
``notif_groups_*``, ``notif_status_*`` + the global toggles). Nothing reads the
legacy columns — the Notifications API and schema use only the granular fields —
so they are removed to avoid divergence.

Revision ID: drop_legacy_notif_001
Revises: merge_cs_bp_001
Create Date: 2026-06-11 08:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "drop_legacy_notif_001"
down_revision: Union[str, Sequence[str], None] = "merge_cs_bp_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.drop_column("notif_sound")
        batch.drop_column("notif_preview")
        batch.drop_column("notif_desktop")


def downgrade() -> None:
    # Recreate with a server_default so the NOT NULL columns backfill on existing
    # rows (they were originally created during the initial table build).
    with op.batch_alter_table("user_preferences") as batch:
        batch.add_column(
            sa.Column(
                "notif_desktop",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(
            sa.Column(
                "notif_preview",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(
            sa.Column(
                "notif_sound",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
