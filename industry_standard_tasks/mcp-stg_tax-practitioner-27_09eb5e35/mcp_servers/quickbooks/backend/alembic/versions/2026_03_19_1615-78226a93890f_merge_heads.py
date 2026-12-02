"""merge heads

Revision ID: 78226a93890f
Revises: e1f2a3b4c5d6, 1be0acd214a9
Create Date: 2026-03-19 16:15:49.389666

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '78226a93890f'
down_revision: Union[str, None] = ('e1f2a3b4c5d6', '1be0acd214a9')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

