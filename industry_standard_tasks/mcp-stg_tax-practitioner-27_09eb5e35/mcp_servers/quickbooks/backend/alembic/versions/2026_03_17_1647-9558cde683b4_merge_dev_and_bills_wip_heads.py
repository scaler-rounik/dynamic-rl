"""merge_dev_and_bills_wip_heads

Revision ID: 9558cde683b4
Revises: h0i1j2k3l4m5, b1c2d3e4f5a6
Create Date: 2026-03-17 16:47:12.269902

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9558cde683b4'
down_revision: Union[str, None] = ('h0i1j2k3l4m5', 'b1c2d3e4f5a6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

