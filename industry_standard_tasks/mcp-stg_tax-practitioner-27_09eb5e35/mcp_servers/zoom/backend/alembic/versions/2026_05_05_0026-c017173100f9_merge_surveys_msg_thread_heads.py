"""merge surveys + msg thread heads

Revision ID: c017173100f9
Revises: seed_surveys_001, add_msg_thread_001
Create Date: 2026-05-05 00:26:00.894570

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c017173100f9'
down_revision: Union[str, None] = ('seed_surveys_001', 'add_msg_thread_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

