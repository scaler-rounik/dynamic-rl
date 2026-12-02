"""add send_message_history to group_info

web.whatsapp.com's Group permissions panel has a "Send message history" toggle
under "Members can:" ("Past messages can be sent to new members."). The clone's
panel lacked it (ticket SCA-1147). Stored per group so the toggle round-trips.

Revision ID: gmh_001
Revises: blarc_001
Create Date: 2026-09-11 02:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'gmh_001'
down_revision: Union[str, None] = 'blarc_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("group_info") as batch_op:
        batch_op.add_column(
            sa.Column(
                "send_message_history",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("group_info") as batch_op:
        batch_op.drop_column("send_message_history")
