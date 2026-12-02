"""merge survey responses and region block heads

Revision ID: 73d2a3bec1a9
Revises: add_survey_responses_001, mtg_region_block_002
Create Date: 2026-05-06 16:52:15.654236

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '73d2a3bec1a9'
down_revision: Union[str, None] = ('add_survey_responses_001', 'mtg_region_block_002')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

