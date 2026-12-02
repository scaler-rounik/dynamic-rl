"""add_pdf_layout_cache

Stores cached PyMuPDF layout analysis per file, keyed on the file's
content sha256 so a re-upload or in-place rewrite invalidates the cache
naturally on the next read.

Revision ID: add_pdf_layout_cache_001
Revises: add_comments_001
Create Date: 2026-05-07 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_pdf_layout_cache_001"
down_revision: Union[str, None] = "add_comments_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pdf_layout_cache",
        sa.Column("file_id", sa.String(length=36), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("computed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["file_id"], ["uploaded_files.id"],
            name=op.f("fk_pdf_layout_cache_file_id_uploaded_files"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("file_id", name=op.f("pk_pdf_layout_cache")),
    )


def downgrade() -> None:
    op.drop_table("pdf_layout_cache")
