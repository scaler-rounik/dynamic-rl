"""merge migration heads

Revision ID: 33d5fe66f93c
Revises: b1c2d3e4f5a7, 50f2d8e8380a
Create Date: 2026-03-19 18:47:04.512831

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '33d5fe66f93c'
down_revision: Union[str, None] = ('b1c2d3e4f5a7', '50f2d8e8380a')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

