"""merge_password_hash_and_conditional_formatting

Revision ID: b3fe86c13165
Revises: 8f8320d99a01, 8d054868c687
Create Date: 2026-03-18 17:13:59.625242

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b3fe86c13165'
down_revision: Union[str, None] = ('8f8320d99a01', '8d054868c687')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

