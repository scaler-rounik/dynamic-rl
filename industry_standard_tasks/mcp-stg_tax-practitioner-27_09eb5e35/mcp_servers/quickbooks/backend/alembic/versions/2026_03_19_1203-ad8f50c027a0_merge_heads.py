"""merge_heads

Revision ID: ad8f50c027a0
Revises: 31eaba0bf261, cd8b8207619e
Create Date: 2026-03-19 12:03:10.089047

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ad8f50c027a0'
down_revision: Union[str, None] = ('31eaba0bf261', 'cd8b8207619e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
