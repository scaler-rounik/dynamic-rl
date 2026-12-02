"""merge_heads_sales_receipt

Revision ID: e24ceef870aa
Revises: 72230b96d6c9, 8a77b4e4666b
Create Date: 2026-03-24 15:29:48.820438

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e24ceef870aa'
down_revision: Union[str, None] = ('72230b96d6c9', '8a77b4e4666b')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

