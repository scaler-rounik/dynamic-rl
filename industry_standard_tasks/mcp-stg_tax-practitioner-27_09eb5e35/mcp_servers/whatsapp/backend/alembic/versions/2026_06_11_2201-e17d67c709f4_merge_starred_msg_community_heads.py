"""merge starred_msg + community heads

Revision ID: e17d67c709f4
Revises: starred_msg_001, 269e3f7876f4
Create Date: 2026-06-11 22:01:22.435438

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e17d67c709f4'
down_revision: Union[str, None] = ('starred_msg_001', '269e3f7876f4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

