"""merge bank transactions head

Revises: a5c63260a752, f2c1b0a9e8d7
Create Date: 2026-03-16 11:31:00.000000

"""
from typing import Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '632b8726869a'
down_revision: Union[str, None] = ('a5c63260a752', 'f2c1b0a9e8d7')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
