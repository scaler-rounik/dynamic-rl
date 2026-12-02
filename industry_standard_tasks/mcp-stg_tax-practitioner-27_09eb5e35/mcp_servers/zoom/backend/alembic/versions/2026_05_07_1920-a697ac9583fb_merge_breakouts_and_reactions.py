"""merge breakouts and reactions

Revision ID: a697ac9583fb
Revises: add_breakout_joined_at_001, merge_nvf_and_templates_001
Create Date: 2026-05-07 19:20:17.742763

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a697ac9583fb'
down_revision: Union[str, None] = ('add_breakout_joined_at_001', 'merge_nvf_and_templates_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

