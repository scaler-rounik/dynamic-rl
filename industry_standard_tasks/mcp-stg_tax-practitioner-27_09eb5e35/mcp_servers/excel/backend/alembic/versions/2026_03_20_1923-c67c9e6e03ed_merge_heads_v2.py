"""merge_heads_v2

Revision ID: c67c9e6e03ed
Revises: fcf84f337283, b3fe86c13165
Create Date: 2026-03-20 19:23:00.894616

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c67c9e6e03ed'
down_revision: Union[str, None] = ('fcf84f337283', 'b3fe86c13165')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

