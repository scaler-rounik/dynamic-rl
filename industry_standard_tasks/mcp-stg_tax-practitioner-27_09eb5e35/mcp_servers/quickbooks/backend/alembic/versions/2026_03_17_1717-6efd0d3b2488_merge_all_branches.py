"""merge_all_branches

Revision ID: 6efd0d3b2488
Revises: 9558cde683b4, dc7df8686c8b
Create Date: 2026-03-17 17:17:17.914779

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6efd0d3b2488'
down_revision: Union[str, None] = ('9558cde683b4', 'dc7df8686c8b')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

