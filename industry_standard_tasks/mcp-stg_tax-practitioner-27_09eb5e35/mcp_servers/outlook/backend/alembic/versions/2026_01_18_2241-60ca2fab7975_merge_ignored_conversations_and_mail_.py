"""merge_ignored_conversations_and_mail_rules

Revision ID: 60ca2fab7975
Revises: 0f4bcba1d6fa, bc654c373d51
Create Date: 2026-01-18 22:41:02.197512

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '60ca2fab7975'
down_revision: Union[str, None] = ('0f4bcba1d6fa', 'bc654c373d51')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

