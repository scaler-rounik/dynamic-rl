"""add_meeting_encryption

Revision ID: add_meeting_enc_001
Revises: add_meeting_opts_001
Create Date: 2026-04-30 17:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_meeting_enc_001"
down_revision: Union[str, None] = "add_meeting_opts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column("encryption", sa.String(16), nullable=False, server_default="enhanced"),
    )


def downgrade() -> None:
    op.drop_column("meetings", "encryption")
