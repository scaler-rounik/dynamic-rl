"""merge_heads

Revision ID: merge_heads_20260326
Revises: 1d9d47e09b21, 419ba50a5d42
Create Date: 2026-03-26 00:01:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'merge_heads_20260326'
down_revision = ('1d9d47e09b21', '419ba50a5d42')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
