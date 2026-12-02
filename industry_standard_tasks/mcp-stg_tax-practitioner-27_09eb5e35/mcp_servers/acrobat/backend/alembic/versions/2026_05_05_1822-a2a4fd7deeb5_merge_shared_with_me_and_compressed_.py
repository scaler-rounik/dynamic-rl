"""merge shared_with_me and compressed heads

Revision ID: a2a4fd7deeb5
Revises: add_shared_with_me_001, add_compressed_001
Create Date: 2026-05-05 18:22:59.139873

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2a4fd7deeb5'
down_revision: Union[str, None] = ('add_shared_with_me_001', 'add_compressed_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

