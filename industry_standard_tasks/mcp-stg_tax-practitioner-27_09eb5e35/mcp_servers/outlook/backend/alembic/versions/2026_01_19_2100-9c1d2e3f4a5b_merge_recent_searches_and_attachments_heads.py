"""merge_recent_searches_and_attachments_heads

Revision ID: 9c1d2e3f4a5b
Revises: a8b9c0d1e2f3, 34e268e4f10d
Create Date: 2026-01-19 21:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c1d2e3f4a5b"
down_revision: Union[str, None] = ("a8b9c0d1e2f3", "34e268e4f10d")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

