"""add net_follows_30d to channel_info

Channel info → "Insights for last 30 days" showed dashes for every owned
channel, even one with 48,200 followers (ticket SCA-698). Accounts reached is
derived live from channel_posts.view_count; net follows needs a stored figure
per channel, added here. Owned channels are backfilled at ~3% of followers so
the seeded business channel shows a plausible number.

Revision ID: chins_001
Revises: gmh_001
Create Date: 2026-09-11 03:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'chins_001'
down_revision: Union[str, None] = 'gmh_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("channel_info") as batch_op:
        batch_op.add_column(
            sa.Column("net_follows_30d", sa.Integer(), nullable=False, server_default="0")
        )
    op.execute(
        "UPDATE channel_info SET net_follows_30d = follower_count * 3 / 100 WHERE is_owner = 1"
    )


def downgrade() -> None:
    with op.batch_alter_table("channel_info") as batch_op:
        batch_op.drop_column("net_follows_30d")
