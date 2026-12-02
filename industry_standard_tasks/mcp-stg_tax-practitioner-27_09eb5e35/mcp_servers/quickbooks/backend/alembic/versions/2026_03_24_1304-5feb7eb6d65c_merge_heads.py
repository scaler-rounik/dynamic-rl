"""merge_heads

Revision ID: 5feb7eb6d65c
Revises: 72230b96d6c9, d03dde139c64
Create Date: 2026-03-24 13:04:53.722707

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5feb7eb6d65c'
down_revision: Union[str, None] = ('72230b96d6c9', 'd03dde139c64')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

