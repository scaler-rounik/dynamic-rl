"""seed_system_meeting_templates

Revision ID: seed_system_meeting_templates_001
Revises: add_meeting_original_host_001
Create Date: 2026-05-07 17:00:00.000000

Seeds the built-in 'Large Meeting' and 'Seminar' templates as is_system=1
rows owned by the default host (id=1). Idempotent.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_system_meeting_templates_001"
down_revision: Union[str, None] = "add_meeting_original_host_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_SYSTEM_TEMPLATES = [
    ("Large Meeting", "{}"),
    ("Seminar", "{}"),
]


def upgrade() -> None:
    conn = op.get_bind()
    for name, settings_json in _SYSTEM_TEMPLATES:
        # Insert only when not already present (by user_id+name+is_system).
        conn.execute(
            text(
                """
                INSERT INTO meeting_templates (
                    user_id, name, settings_json, is_system,
                    created_at, updated_at
                )
                SELECT 1, :name, :settings, 1,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                WHERE NOT EXISTS (
                    SELECT 1 FROM meeting_templates
                    WHERE user_id = 1 AND name = :name AND is_system = 1
                )
                """
            ),
            {"name": name, "settings": settings_json},
        )


def downgrade() -> None:
    conn = op.get_bind()
    for name, _ in _SYSTEM_TEMPLATES:
        conn.execute(
            text(
                "DELETE FROM meeting_templates WHERE user_id = 1 AND name = :name AND is_system = 1"
            ),
            {"name": name},
        )
