"""merge_heads

Revision ID: dc7df8686c8b
Revises: h0i1j2k3l4m5, a3b4c5d6e7f8
Create Date: 2026-03-17 16:58:35.616250

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'dc7df8686c8b'
down_revision: Union[str, None] = ('h0i1j2k3l4m5', 'a3b4c5d6e7f8')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

