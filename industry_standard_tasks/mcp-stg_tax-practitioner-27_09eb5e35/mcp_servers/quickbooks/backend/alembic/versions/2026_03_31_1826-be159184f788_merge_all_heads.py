"""merge_all_heads

Revision ID: be159184f788
Revises: 54cd1645497f, 365955c19dfe
Create Date: 2026-03-31 18:26:20.042151

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'be159184f788'
down_revision: Union[str, None] = ('54cd1645497f', '365955c19dfe')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

