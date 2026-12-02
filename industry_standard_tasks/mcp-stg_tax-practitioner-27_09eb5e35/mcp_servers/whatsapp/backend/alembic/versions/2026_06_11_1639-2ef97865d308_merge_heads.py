"""merge heads

Revision ID: 2ef97865d308
Revises: add_bp_categories_001, c8f2a1b3d4e5
Create Date: 2026-06-11 16:39:20.852566

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2ef97865d308'
down_revision: Union[str, None] = ('add_bp_categories_001', 'c8f2a1b3d4e5')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

