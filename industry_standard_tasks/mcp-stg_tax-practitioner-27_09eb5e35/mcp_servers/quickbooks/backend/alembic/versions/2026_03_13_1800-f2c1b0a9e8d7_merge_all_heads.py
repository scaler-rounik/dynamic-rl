"""merge_all_heads

Revision ID: f2c1b0a9e8d7
Revises: categories_api_0535, b7e4d94f0c8a, c9f8e7d6b5a4
Create Date: 2026-03-13 18:00:00.000000

"""
from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = 'f2c1b0a9e8d7'
down_revision: Union[str, Sequence[str], None] = ('categories_api_0535', 'b7e4d94f0c8a', 'c9f8e7d6b5a4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
