"""add invite_via_link_enabled column to group_info

Revision ID: a8f3c2e91d44
Revises: 5c16cb7b1942
Create Date: 2026-06-09 20:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a8f3c2e91d44"
down_revision: Union[str, None] = "5c16cb7b1942"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("group_info", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "invite_via_link_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("group_info", schema=None) as batch_op:
        batch_op.drop_column("invite_via_link_enabled")
