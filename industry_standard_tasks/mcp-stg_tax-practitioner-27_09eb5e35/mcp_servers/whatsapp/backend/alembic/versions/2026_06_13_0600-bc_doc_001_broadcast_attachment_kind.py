"""add attachment_kind + attachment_name to broadcasts

Lets a broadcast carry a document attachment (not just an image). Per-recipient
messages branch on ``attachment_kind`` to create the right MessageMedia row,
and the audience-conversation feed renders a document chip when set.

Revision ID: bc_doc_001
Revises: bc_star_001
Create Date: 2026-06-13 06:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_doc_001"
down_revision: Union[str, None] = "bc_star_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("broadcasts", sa.Column("attachment_kind", sa.String(length=16), nullable=True))
    op.add_column("broadcasts", sa.Column("attachment_name", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("broadcasts", "attachment_name")
    op.drop_column("broadcasts", "attachment_kind")
