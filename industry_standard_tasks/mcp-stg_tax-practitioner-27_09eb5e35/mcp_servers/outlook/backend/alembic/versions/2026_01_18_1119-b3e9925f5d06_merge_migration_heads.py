"""merge_migration_heads

Revision ID: b3e9925f5d06
Revises: a1b2c3d4e5f6, d17a61d7fcf2
Create Date: 2026-01-18 11:19:05.494966

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b3e9925f5d06'
down_revision: Union[str, None] = ('a1b2c3d4e5f6', 'd17a61d7fcf2')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

