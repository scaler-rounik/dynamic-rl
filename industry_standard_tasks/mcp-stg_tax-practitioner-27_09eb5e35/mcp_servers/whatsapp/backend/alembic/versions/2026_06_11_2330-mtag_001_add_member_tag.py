"""add member_tag column to group_members

Lets the signed-in user store a 30-char tag describing their role in a
specific group; surfaced under their name in the group's members list.

Revision ID: mtag_001
Revises: msg_product_001
Create Date: 2026-06-11 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "mtag_001"
down_revision: Union[str, None] = "msg_product_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("group_members", schema=None) as batch_op:
        batch_op.add_column(sa.Column("member_tag", sa.String(length=30), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("group_members", schema=None) as batch_op:
        batch_op.drop_column("member_tag")
