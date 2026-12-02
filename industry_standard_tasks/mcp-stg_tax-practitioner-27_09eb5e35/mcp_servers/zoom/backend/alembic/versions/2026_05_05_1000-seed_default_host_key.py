"""seed_default_host_key

Revision ID: seed_host_key_001
Revises: add_phone_label_001
Create Date: 2026-05-05 10:00:00.000000

Seeds a 6-digit host_key for user id=1 so the host-key reveal in the
profile UI has a value to show.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_host_key_001"
down_revision: Union[str, None] = "add_phone_label_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        text(
            """
            UPDATE users
            SET host_key = '944032'
            WHERE id = 1 AND (host_key IS NULL OR host_key = '')
            """
        )
    )


def downgrade() -> None:
    op.execute(
        text("UPDATE users SET host_key = NULL WHERE id = 1 AND host_key = '944032'")
    )
