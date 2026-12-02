"""merge_all_heads

Revision ID: d66c7c74854c
Revises: 6efd0d3b2488, c38c5b310a18
Create Date: 2026-03-17 17:42:06.400925

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd66c7c74854c'
down_revision: Union[str, None] = ('6efd0d3b2488', 'c38c5b310a18')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

