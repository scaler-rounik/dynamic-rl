"""channel_info: add is_following flag

Distinguishes channels the user follows (shown in the Channels list, bell
header) from not-followed channels (Discover, Follow header). Both stay
viewable. Defaults to 1 so existing seeded channels remain "followed".

Revision ID: add_channel_is_following_001
Revises: add_channel_is_owner_001
Create Date: 2026-06-11 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_channel_is_following_001"
down_revision: Union[str, Sequence[str], None] = "add_channel_is_owner_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("channel_info") as batch:
        batch.add_column(
            sa.Column(
                "is_following",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("1"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("channel_info") as batch:
        batch.drop_column("is_following")
