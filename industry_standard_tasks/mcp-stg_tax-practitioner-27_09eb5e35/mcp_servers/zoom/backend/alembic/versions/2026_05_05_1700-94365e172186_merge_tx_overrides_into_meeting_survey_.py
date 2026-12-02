"""merge tx_overrides into meeting_survey head

Revision ID: 94365e172186
Revises: tx_overrides_001, 720ed5c9ad19
Create Date: 2026-05-05 17:00:37.586613

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '94365e172186'
down_revision: Union[str, None] = ('tx_overrides_001', '720ed5c9ad19')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

