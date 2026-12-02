"""channel_info: add is_owner flag

Distinguishes channels the signed-in user created/owns (composer + "Start
growing" state) from channels they only follow (read-only). Defaults to 0 so
existing seeded channels remain "followed".

Revision ID: add_channel_is_owner_001
Revises: drop_legacy_notif_001
Create Date: 2026-06-11 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_channel_is_owner_001"
down_revision: Union[str, Sequence[str], None] = "269e3f7876f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("channel_info") as batch:
        batch.add_column(
            sa.Column(
                "is_owner",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("channel_info") as batch:
        batch.drop_column("is_owner")
