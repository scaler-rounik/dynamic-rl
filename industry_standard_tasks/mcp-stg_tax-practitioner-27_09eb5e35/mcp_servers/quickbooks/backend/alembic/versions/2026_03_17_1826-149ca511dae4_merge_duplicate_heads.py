"""merge_duplicate_heads

Revision ID: 149ca511dae4
Revises: 118f24775cbd, 8afcfb93eb76
Create Date: 2026-03-17 18:26:47.749266

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '149ca511dae4'
down_revision: Union[str, None] = ('118f24775cbd', '8afcfb93eb76')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

