"""seed_default_user

Revision ID: seed_default_user_001
Revises: add_zoom_schema_001
Create Date: 2026-04-28 12:00:00.000000

Inserts the default host user (Sarah Mitchell, id=1) so newly created
meetings have a valid host_id foreign key. Idempotent on id.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_default_user_001"
down_revision: Union[str, None] = "add_zoom_schema_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        text(
            """
            INSERT OR IGNORE INTO users (
                id, email, display_name, first_name, last_name,
                avatar_initials_color, time_zone, language, date_format, time_format,
                plan_type, pmi, pmi_passcode, pmi_use_for_instant, is_account_owner
            ) VALUES (
                1, 'sarah.mitchell@example.com', 'Sarah Mitchell', 'Sarah', 'Mitchell',
                '#3a8d6b', 'America/Los_Angeles', 'en', 'mm/dd/yyyy', '12h',
                'workplace_basic', '86080747370', 'K9mZg7', 0, 1
            )
            """
        )
    )


def downgrade() -> None:
    op.execute(text("DELETE FROM users WHERE id = 1"))
