"""merge status_privacy and contacts/pin heads

Revision ID: merge_heads_001
Revises: 996d84394793, f1a2c5d3e604
Create Date: 2026-06-10 21:39:47.039710

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'merge_heads_001'
down_revision: Union[str, None] = ('996d84394793', 'f1a2c5d3e604')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

