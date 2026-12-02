"""merge_payment_fields_and_existing_heads

Revision ID: 7629ef3ad125
Revises: a1b2c3d4e5f8, 0bf7f81a3694
Create Date: 2026-03-23 13:32:00.313950

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7629ef3ad125'
down_revision: Union[str, None] = ('a1b2c3d4e5f8', '0bf7f81a3694')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

