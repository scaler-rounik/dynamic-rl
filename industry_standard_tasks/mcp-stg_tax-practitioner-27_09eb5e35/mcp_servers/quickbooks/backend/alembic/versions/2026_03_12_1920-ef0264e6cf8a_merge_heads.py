"""merge_heads

Revision ID: ef0264e6cf8a
Revises: 334fa6310126, 682983ffc771
Create Date: 2026-03-12 19:20:26.532957

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ef0264e6cf8a'
down_revision: Union[str, None] = ('334fa6310126', '682983ffc771')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

