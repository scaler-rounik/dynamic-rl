"""add region column to channel_info

Backs the "Region" filter on the Find-channels directory (default "India").

Revision ID: chan_region_001
Revises: rep_001
Create Date: 2026-06-13 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "chan_region_001"
down_revision: Union[str, None] = "rep_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channel_info", sa.Column("region", sa.String(length=64), nullable=True))
    op.create_index("ix_channel_info_region", "channel_info", ["region"])


def downgrade() -> None:
    op.drop_index("ix_channel_info_region", table_name="channel_info")
    op.drop_column("channel_info", "region")
