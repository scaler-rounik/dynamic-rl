"""merge_heads

Revision ID: 0bf7f81a3694
Revises: 52a93b56808d, 92512c6da7fd
Create Date: 2026-03-23 16:05:43.194885

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0bf7f81a3694'
down_revision: Union[str, None] = ('52a93b56808d', '92512c6da7fd')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

