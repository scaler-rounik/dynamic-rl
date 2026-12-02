"""add_user_profile_extras

Revision ID: add_user_profile_extras_001
Revises: seed_default_profile_001
Create Date: 2026-05-04 16:00:00.000000

Adds company, name_pronunciation, manager columns to users so the
Edit Profile form can persist them.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_user_profile_extras_001"
down_revision: Union[str, None] = "seed_default_profile_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("company", sa.String(length=255), nullable=True))
        batch.add_column(
            sa.Column("name_pronunciation", sa.String(length=255), nullable=True)
        )
        batch.add_column(sa.Column("manager", sa.String(length=255), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("manager")
        batch.drop_column("name_pronunciation")
        batch.drop_column("company")
