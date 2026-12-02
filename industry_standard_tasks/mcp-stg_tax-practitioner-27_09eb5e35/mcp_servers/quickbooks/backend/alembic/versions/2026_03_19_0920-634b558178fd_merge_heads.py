"""merge_heads

Revision ID: 634b558178fd
Revises: 56b1ca455cb6, cd8b8207619e
Create Date: 2026-03-19 09:20:43.111850

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


    # revision identifiers, used by Alembic.
revision: str = '634b558178fd'
down_revision: Union[str, None] = ('56b1ca455cb6', 'cd8b8207619e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

