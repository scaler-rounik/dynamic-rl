"""merge_multiple_heads

Revision ID: 118f24775cbd
Revises: 68518144a8c4, d66c7c74854c
Create Date: 2026-03-17 12:36:29.044285

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '118f24775cbd'
down_revision: Union[str, None] = ('68518144a8c4', 'd66c7c74854c')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

