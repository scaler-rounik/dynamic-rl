"""merge chan_region_001 + bc_mute_001 heads

No-op merge — both parents already added their own columns / indexes in
isolation. This revision exists only to collapse the divergent branches
into a single head so subsequent migrations have one parent to chain off.

Revision ID: merge_001
Revises: chan_region_001, bc_mute_001
Create Date: 2026-06-13 21:00:00.000000

"""
from typing import Sequence, Union


revision: str = "merge_001"
down_revision: Union[str, Sequence[str], None] = ("chan_region_001", "bc_mute_001")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
