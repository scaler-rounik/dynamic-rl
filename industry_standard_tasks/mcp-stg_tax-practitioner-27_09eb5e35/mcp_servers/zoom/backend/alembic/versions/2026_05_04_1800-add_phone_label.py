"""add_phone_label

Revision ID: add_phone_label_001
Revises: add_user_zmail_001
Create Date: 2026-05-04 18:00:00.000000

Adds phone_label column on users so the phone modal can persist the
selected label (Mobile, Work, Home, Other).
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_phone_label_001"
down_revision: Union[str, None] = "add_user_zmail_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("phone_label", sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("phone_label")
