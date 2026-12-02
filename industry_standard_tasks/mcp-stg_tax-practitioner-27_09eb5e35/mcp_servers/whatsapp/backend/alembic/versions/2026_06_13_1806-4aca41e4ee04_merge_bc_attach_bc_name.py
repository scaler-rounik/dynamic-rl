"""merge bc_attach + bc_name

Revision ID: 4aca41e4ee04
Revises: bc_attach_001, bc_name_001
Create Date: 2026-06-13 18:06:33.363577

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4aca41e4ee04'
down_revision: Union[str, None] = ('bc_attach_001', 'bc_name_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

