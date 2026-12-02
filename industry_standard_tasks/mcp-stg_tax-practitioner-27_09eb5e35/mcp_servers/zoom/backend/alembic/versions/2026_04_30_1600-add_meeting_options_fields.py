"""add_meeting_options_fields

Revision ID: add_meeting_opts_001
Revises: merge_emp_rec_001
Create Date: 2026-04-30 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_meeting_opts_001"
down_revision: Union[str, None] = "merge_emp_rec_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column("alternative_hosts", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("meetings", "alternative_hosts")
