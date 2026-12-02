"""merge_heads_appointments

Revision ID: 9b248243bb26
Revises: c1d2e3f4a5b6, 149ca511dae4
Create Date: 2026-03-18 12:32:18.338302

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9b248243bb26'
down_revision: Union[str, None] = ('c1d2e3f4a5b6', '149ca511dae4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

