"""channel_info: add discover-directory fields

Adds the columns powering the "Find channels" directory:
  - category        (entertainment / sports / news / ... ; null = not listed)
  - activity_score  ("Most active" filter ranking)
  - is_featured     ("Explore channels" featured row + default "Explore" order)

Revision ID: add_channel_directory_001
Revises: add_channel_is_following_001
Create Date: 2026-06-11 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_channel_directory_001"
down_revision: Union[str, Sequence[str], None] = "add_channel_is_following_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("channel_info") as batch:
        batch.add_column(sa.Column("category", sa.String(length=32), nullable=True))
        batch.add_column(
            sa.Column(
                "activity_score",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch.add_column(
            sa.Column(
                "is_featured",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
    op.create_index(
        "ix_channel_info_category", "channel_info", ["category"]
    )


def downgrade() -> None:
    op.drop_index("ix_channel_info_category", table_name="channel_info")
    with op.batch_alter_table("channel_info") as batch:
        batch.drop_column("is_featured")
        batch.drop_column("activity_score")
        batch.drop_column("category")
