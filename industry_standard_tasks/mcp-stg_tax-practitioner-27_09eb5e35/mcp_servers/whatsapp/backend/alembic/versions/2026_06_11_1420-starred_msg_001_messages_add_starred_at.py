"""messages: add starred_at

Revision ID: starred_msg_001
Revises: merge_heads_001
Create Date: 2026-06-11 14:20:59.237719

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'starred_msg_001'
down_revision: Union[str, None] = 'merge_heads_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("starred_at", sa.DateTime(), nullable=True))
    op.create_index(
        "ix_messages_starred_at", "messages", ["starred_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_messages_starred_at", table_name="messages")
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("starred_at")

