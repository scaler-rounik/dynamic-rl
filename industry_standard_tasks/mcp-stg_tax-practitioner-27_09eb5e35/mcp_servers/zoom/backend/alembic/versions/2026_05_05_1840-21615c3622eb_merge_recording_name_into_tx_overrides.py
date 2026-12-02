"""merge_recording_name_into_tx_overrides

Revision ID: 21615c3622eb
Revises: rec_name_001, 94365e172186
Create Date: 2026-05-05 18:40:24.963277

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '21615c3622eb'
down_revision: Union[str, None] = ('rec_name_001', '94365e172186')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

