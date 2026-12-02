"""merge_inventory_and_dev_heads

Revision ID: c38c5b310a18
Revises: 61510ace6d1f, 9558cde683b4
Create Date: 2026-03-17 17:28:02.022672

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c38c5b310a18'
down_revision: Union[str, None] = ('61510ace6d1f', '9558cde683b4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

