"""merge fulfillment_status head

Revision ID: 61510ace6d1f
Revises: b4e6f8a0c2d3, f7a8b9c0d1e2
Create Date: 2026-03-17 11:36:08.988118

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '61510ace6d1f'
down_revision: Union[str, None] = ('b4e6f8a0c2d3', 'f7a8b9c0d1e2')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

