"""add name column to recordings

Revision ID: rec_name_001
Revises: 720ed5c9ad19
Create Date: 2026-05-05 17:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "rec_name_001"
down_revision: Union[str, None] = "720ed5c9ad19"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("recordings") as batch:
        batch.add_column(
            sa.Column(
                "name",
                sa.String(length=255),
                nullable=False,
                server_default="Recording 1",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("recordings") as batch:
        batch.drop_column("name")
