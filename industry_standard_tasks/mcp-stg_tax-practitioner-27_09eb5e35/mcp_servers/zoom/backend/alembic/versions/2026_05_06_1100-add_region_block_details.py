"""add region_block_mode and region_block_countries to meetings

Revision ID: mtg_region_block_002
Revises: mtg_registration_001
Create Date: 2026-05-06 11:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "mtg_region_block_002"
down_revision: Union[str, None] = "mtg_registration_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("meetings") as batch:
        batch.add_column(
            sa.Column(
                "region_block_mode",
                sa.String(length=8),
                nullable=False,
                server_default=sa.text("'block'"),
            )
        )
        batch.add_column(
            sa.Column(
                "region_block_countries",
                sa.Text(),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("meetings") as batch:
        batch.drop_column("region_block_countries")
        batch.drop_column("region_block_mode")
