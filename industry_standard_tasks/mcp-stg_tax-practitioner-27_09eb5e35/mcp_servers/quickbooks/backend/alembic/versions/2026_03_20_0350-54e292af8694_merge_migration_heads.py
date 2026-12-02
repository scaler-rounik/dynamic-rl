"""merge migration heads

Revision ID: 54e292af8694
Revises: da896cb02ab9, 6327ebf48f8e
Create Date: 2026-03-20 03:50:18.340596

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '54e292af8694'
down_revision: Union[str, None] = ('da896cb02ab9', '6327ebf48f8e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

