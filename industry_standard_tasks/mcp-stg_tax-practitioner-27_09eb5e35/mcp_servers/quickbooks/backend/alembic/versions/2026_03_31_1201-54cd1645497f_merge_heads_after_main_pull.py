"""merge heads after main pull

Revision ID: 54cd1645497f
Revises: c0b832c4b983, bd19a244c20e
Create Date: 2026-03-31 12:01:55.008707

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '54cd1645497f'
down_revision: Union[str, None] = ('c0b832c4b983', 'bd19a244c20e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

