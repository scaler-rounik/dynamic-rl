"""add_message_thread_fields

Revision ID: add_msg_thread_001
Revises: add_meeting_msgs_001
Create Date: 2026-05-04 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_msg_thread_001"
down_revision: Union[str, None] = "add_meeting_msgs_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("meeting_messages") as batch:
        batch.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("edited_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("deleted_at", sa.DateTime(), nullable=True))
        batch.create_foreign_key(
            "fk_meeting_messages_parent_id",
            "meeting_messages",
            ["parent_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    with op.batch_alter_table("meeting_messages") as batch:
        batch.drop_constraint("fk_meeting_messages_parent_id", type_="foreignkey")
        batch.drop_column("deleted_at")
        batch.drop_column("edited_at")
        batch.drop_column("parent_id")
