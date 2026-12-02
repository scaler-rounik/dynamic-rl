"""merge alembic heads

Revision ID: da896cb02ab9
Revises: 78226a93890f, 957b079afcab
Create Date: 2026-03-19 22:42:01.717979

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'da896cb02ab9'
down_revision: Union[str, Sequence[str], None] = ('78226a93890f', '957b079afcab')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

