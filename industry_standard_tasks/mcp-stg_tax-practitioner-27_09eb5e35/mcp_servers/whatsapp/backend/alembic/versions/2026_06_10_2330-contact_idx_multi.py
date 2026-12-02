"""message_contacts: composite PK (message_id, idx) — many per message

Revision ID: 5e8af4c12b9d
Revises: 7d3c1ab95e62
Create Date: 2026-06-10 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5e8af4c12b9d"
down_revision: Union[str, Sequence[str], None] = "7d3c1ab95e62"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A single share action with N contacts now creates one message + N rows,
    # so message_id can no longer be the sole PK. Drop and recreate with a
    # composite (message_id, idx) PK. SQLite makes column-level PK changes
    # painful; recreate is simpler — there's no production data yet.
    op.drop_table("message_contacts")
    op.create_table(
        "message_contacts",
        sa.Column("message_id", sa.String(length=64), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("contact_jid", sa.String(length=80), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("phone_e164", sa.String(length=32), nullable=True),
        sa.Column("profile_picture_url", sa.String(length=512), nullable=True),
        sa.PrimaryKeyConstraint("message_id", "idx"),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
    )


def downgrade() -> None:
    op.drop_table("message_contacts")
    op.create_table(
        "message_contacts",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("contact_jid", sa.String(length=80), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("phone_e164", sa.String(length=32), nullable=True),
        sa.Column("profile_picture_url", sa.String(length=512), nullable=True),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.id"], ondelete="CASCADE"
        ),
    )
