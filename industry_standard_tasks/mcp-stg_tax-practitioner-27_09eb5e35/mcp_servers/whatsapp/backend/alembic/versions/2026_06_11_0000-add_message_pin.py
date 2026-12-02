"""messages: add pinned_at + pin_expires_at columns

Revision ID: f1a2c5d3e604
Revises: 5e8af4c12b9d
Create Date: 2026-06-11 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a2c5d3e604"
down_revision: Union[str, Sequence[str], None] = "5e8af4c12b9d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Pinned-message state lives on the message itself: pinned_at is set when
    # the user pins the message, pin_expires_at is computed from the picked
    # duration (24h / 7d / 30d). NULL pinned_at = not pinned.
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("pinned_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("pin_expires_at", sa.DateTime(), nullable=True))
    op.create_index(
        "ix_messages_chat_pinned",
        "messages",
        ["chat_id", "pinned_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_messages_chat_pinned", table_name="messages")
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("pin_expires_at")
        batch.drop_column("pinned_at")
