"""merge profile + surveys heads

Revision ID: 89bdde439354
Revises: c017173100f9, trim_sessions_001
Create Date: 2026-05-05 01:12:30.406756

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '89bdde439354'
down_revision: Union[str, None] = ('c017173100f9', 'trim_sessions_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

