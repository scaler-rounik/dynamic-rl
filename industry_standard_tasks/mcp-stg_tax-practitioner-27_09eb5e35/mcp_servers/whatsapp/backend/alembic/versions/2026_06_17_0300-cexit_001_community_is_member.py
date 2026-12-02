"""add is_member flag to communities

Lets the user exit a community without destroying it: ⋮ → Exit community now
flips ``communities.is_member`` to 0 (the community leaves the Communities list
but its announcement chat survives for a read-only preview), while "Exit and
delete for me" still hard-deletes the row.

Revision ID: cexit_001
Revises: fwdch_001
Create Date: 2026-06-17 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cexit_001"
down_revision: Union[str, None] = "fwdch_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "communities",
        sa.Column(
            "is_member",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )


def downgrade() -> None:
    op.drop_column("communities", "is_member")
