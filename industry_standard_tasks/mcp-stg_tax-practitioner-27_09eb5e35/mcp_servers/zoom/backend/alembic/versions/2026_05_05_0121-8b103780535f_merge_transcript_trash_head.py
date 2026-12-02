"""merge transcript_trash head

Revision ID: 8b103780535f
Revises: 89bdde439354, add_transcript_trash_001
Create Date: 2026-05-05 01:21:45.954005

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8b103780535f'
down_revision: Union[str, None] = ('89bdde439354', 'add_transcript_trash_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

