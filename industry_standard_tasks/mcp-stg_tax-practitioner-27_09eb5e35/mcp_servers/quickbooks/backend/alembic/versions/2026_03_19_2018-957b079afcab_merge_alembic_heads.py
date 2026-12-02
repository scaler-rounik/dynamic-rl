"""merge alembic heads

Revision ID: 957b079afcab
Revises: 1be0acd214a9, 33d5fe66f93c
Create Date: 2026-03-19 20:18:44.541448

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '957b079afcab'
down_revision: Union[str, None] = ('1be0acd214a9', '33d5fe66f93c')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

