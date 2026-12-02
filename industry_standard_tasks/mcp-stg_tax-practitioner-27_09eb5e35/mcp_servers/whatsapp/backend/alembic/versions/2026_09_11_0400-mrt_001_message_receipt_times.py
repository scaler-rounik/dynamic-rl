"""add delivered_at / read_at receipt timestamps to messages

Message info on web.whatsapp.com shows a "Read" time and a "Delivered" time
for your own messages; the clone only had the aggregate `status` code and
showed "Read by" with no times (ticket SCA-1046). New nullable columns, backfilled
deterministically from each message's own timestamp for seeded outgoing
messages (delivered 20 s–3 min after send; read 1–30 min after delivery).

Revision ID: mrt_001
Revises: chins_001
Create Date: 2026-09-11 04:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'mrt_001'
down_revision: Union[str, None] = 'chins_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch_op:
        batch_op.add_column(sa.Column("delivered_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("read_at", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE messages SET delivered_at = datetime(timestamp, '+' || (20 + (rowid * 37) % 160) || ' seconds') "
        "WHERE from_me = 1 AND status >= 3 AND type != 'system'"
    )
    op.execute(
        "UPDATE messages SET read_at = datetime(delivered_at, '+' || (60 + (rowid * 53) % 1740) || ' seconds') "
        "WHERE from_me = 1 AND status >= 4 AND type != 'system' AND delivered_at IS NOT NULL"
    )


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch_op:
        batch_op.drop_column("read_at")
        batch_op.drop_column("delivered_at")
