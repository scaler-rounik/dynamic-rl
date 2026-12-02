"""merge bc_doc + msg_rep

Revision ID: 530d315d94ae
Revises: bc_doc_001, msg_rep_001
Create Date: 2026-06-13 18:39:41.259762

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '530d315d94ae'
down_revision: Union[str, None] = ('bc_doc_001', 'msg_rep_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

