"""merge_heads

Revision ID: fcf84f337283
Revises: af621e885258, 1cfe4b102f54
Create Date: 2026-03-17 18:23:23.383260

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fcf84f337283'
down_revision: Union[str, None] = ('af621e885258', '1cfe4b102f54')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

