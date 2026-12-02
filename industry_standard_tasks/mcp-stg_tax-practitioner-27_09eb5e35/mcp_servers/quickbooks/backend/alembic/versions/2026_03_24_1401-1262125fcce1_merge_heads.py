"""merge_heads

Revision ID: 1262125fcce1
Revises: f0fd3f7ca87c, e24ceef870aa
Create Date: 2026-03-24 14:01:55.342930

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1262125fcce1'
down_revision: Union[str, None] = ('f0fd3f7ca87c', 'e24ceef870aa')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

