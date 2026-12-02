"""merge_status_privacy_and_catalogue_heads

Revision ID: 996d84394793
Revises: add_status_privacy_001, 2b78d3e4cdbc
Create Date: 2026-06-10 17:23:22.309705

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '996d84394793'
down_revision: Union[str, None] = ('add_status_privacy_001', '2b78d3e4cdbc')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

