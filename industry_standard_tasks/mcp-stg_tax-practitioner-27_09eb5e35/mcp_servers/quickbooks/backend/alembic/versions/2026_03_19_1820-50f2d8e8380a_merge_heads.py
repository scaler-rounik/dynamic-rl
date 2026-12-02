"""merge heads

Revision ID: 50f2d8e8380a
Revises: a9b8c7d6e5f4, ad8f50c027a0
Create Date: 2026-03-19 18:20:32.384208

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '50f2d8e8380a'
down_revision: Union[str, None] = ('a9b8c7d6e5f4', 'ad8f50c027a0')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

