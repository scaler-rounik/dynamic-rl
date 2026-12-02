"""add community_members.phone_e164

Powers the "View members" row context-menu (Message X / View X), which
resolves-or-creates a 1:1 chat with the member by phone.

Revision ID: cmem_phone_001
Revises: ccan_001
Create Date: 2026-06-16 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cmem_phone_001"
down_revision: Union[str, Sequence[str], None] = "cnames_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("community_members") as batch:
        batch.add_column(sa.Column("phone_e164", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("community_members") as batch:
        batch.drop_column("phone_e164")
