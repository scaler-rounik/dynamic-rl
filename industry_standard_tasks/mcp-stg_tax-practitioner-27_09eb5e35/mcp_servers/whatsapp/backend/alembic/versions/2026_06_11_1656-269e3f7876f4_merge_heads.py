"""merge heads

Revision ID: 269e3f7876f4
Revises: drop_legacy_notif_001, 2ef97865d308
Create Date: 2026-06-11 16:56:56.935401

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '269e3f7876f4'
down_revision: Union[str, None] = ('drop_legacy_notif_001', '2ef97865d308')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

