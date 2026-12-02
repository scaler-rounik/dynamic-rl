"""add cover_photo_url to business_profiles

Revision ID: add_bp_cover_001
Revises: merge_heads_001
Create Date: 2026-06-10 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_bp_cover_001"
down_revision: Union[str, None] = "merge_heads_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("business_profiles", schema=None) as batch_op:
        batch_op.add_column(sa.Column("cover_photo_url", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("business_profiles", schema=None) as batch_op:
        batch_op.drop_column("cover_photo_url")
