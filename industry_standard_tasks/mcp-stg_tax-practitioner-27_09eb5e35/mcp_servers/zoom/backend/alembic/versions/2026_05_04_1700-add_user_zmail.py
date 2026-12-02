"""add_user_zmail

Revision ID: add_user_zmail_001
Revises: add_user_profile_extras_001
Create Date: 2026-05-04 17:00:00.000000

Adds zmail (Zoom Mail address) column on users.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_user_zmail_001"
down_revision: Union[str, None] = "add_user_profile_extras_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("zmail", sa.String(length=255), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("zmail")
