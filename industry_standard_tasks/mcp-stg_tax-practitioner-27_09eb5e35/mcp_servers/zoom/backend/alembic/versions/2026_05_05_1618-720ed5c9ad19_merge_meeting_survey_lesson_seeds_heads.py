"""merge meeting_survey lesson_seeds heads

Revision ID: 720ed5c9ad19
Revises: meeting_survey_001, seed_rec_003_001
Create Date: 2026-05-05 16:18:32.134223

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '720ed5c9ad19'
down_revision: Union[str, None] = ('meeting_survey_001', 'seed_rec_003_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

