"""merge chat-settings and business-profile heads

Two migration lines branched off ``merge_heads_001`` in parallel:
  * chat settings:     … → d9a3b2c1e4f6 → e1f2a3b4c5d6
  * business profile:  merge_heads_001 → add_bp_cover_001 → add_bp_categories_001

This empty merge revision rejoins them into a single head. No schema changes.

Revision ID: merge_cs_bp_001
Revises: e1f2a3b4c5d6, add_bp_categories_001
Create Date: 2026-06-11 07:00:00.000000

"""
from typing import Sequence, Union


revision: str = "merge_cs_bp_001"
down_revision: Union[str, Sequence[str], None] = (
    "e1f2a3b4c5d6",
    "add_bp_categories_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
