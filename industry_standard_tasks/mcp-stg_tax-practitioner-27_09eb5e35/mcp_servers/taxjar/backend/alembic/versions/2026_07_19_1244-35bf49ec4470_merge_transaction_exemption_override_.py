"""Merge transaction_exemption_override with nexus/filing migrations

Revision ID: 35bf49ec4470
Revises: a7b8c9d0e1f2, cd1a64244a7e
Create Date: 2026-07-19 12:44:30.924157

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '35bf49ec4470'
down_revision: Union[str, None] = ('a7b8c9d0e1f2', 'cd1a64244a7e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

