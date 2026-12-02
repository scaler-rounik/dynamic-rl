"""merge heads: conditional_formatting and stock_images

Revision ID: 31b75d502fce
Revises: af621e885258, 1cfe4b102f54
Create Date: 2026-03-17 16:35:32.515371

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '31b75d502fce'
down_revision: Union[str, None] = ('af621e885258', '1cfe4b102f54')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

