"""merge_employees_recordings

Revision ID: merge_emp_rec_001
Revises: seed_employees_001, seed_recordings_001
Create Date: 2026-04-30 14:45:34.970448

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'merge_emp_rec_001'
down_revision: Union[str, None] = ('seed_employees_001', 'seed_recordings_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

