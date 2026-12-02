"""link channel admin invites to their chat message

Stores the id of the invite message sent into the invited contact's 1:1 chat, so
that specific bubble can tell whether *its* invite is still active. Without this,
re-inviting the same contact (same channel+contact slot) made every prior invite
bubble in that chat flip back to "View invite".

Revision ID: caimsg_001
Revises: cexit_001
Create Date: 2026-06-17 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "caimsg_001"
down_revision: Union[str, None] = "cexit_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "channel_admin_invites",
        sa.Column("message_id", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("channel_admin_invites", "message_id")
