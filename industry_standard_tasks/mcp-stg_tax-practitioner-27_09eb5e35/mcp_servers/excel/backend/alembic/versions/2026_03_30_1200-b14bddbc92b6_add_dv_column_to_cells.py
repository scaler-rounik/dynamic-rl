"""add dv column to cells

Revision ID: b14bddbc92b6
Revises: e5f6a7b8c9d0
Create Date: 2026-03-30 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b14bddbc92b6"
down_revision: Union[str, None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cells", sa.Column("dv", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("cells", "dv")
