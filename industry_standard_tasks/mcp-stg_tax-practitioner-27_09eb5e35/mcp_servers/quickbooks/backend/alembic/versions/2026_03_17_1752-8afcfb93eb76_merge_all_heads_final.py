"""merge_all_heads_final

Revision ID: 8afcfb93eb76
Revises: 632b8726869a, d66c7c74854c
Create Date: 2026-03-17 17:52:42.021404

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8afcfb93eb76'
down_revision: Union[str, None] = ('632b8726869a', 'd66c7c74854c')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

