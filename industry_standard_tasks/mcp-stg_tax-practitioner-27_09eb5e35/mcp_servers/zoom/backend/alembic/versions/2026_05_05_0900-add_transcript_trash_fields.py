"""add_transcript_trash_fields

Revision ID: add_transcript_trash_001
Revises: add_msg_thread_001
Create Date: 2026-05-05 09:00:00.000000

Adds in_trash + trashed_at to transcripts so trashed standalone transcripts
appear under the "Deleted transcripts" sub-tab and remain recoverable for
30 days, mirroring the recordings convention.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_transcript_trash_001"
down_revision: Union[str, None] = "add_msg_thread_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("transcripts") as batch:
        batch.add_column(
            sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(sa.Column("trashed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("transcripts") as batch:
        batch.drop_column("trashed_at")
        batch.drop_column("in_trash")
