"""Initial Excel backend schema with all 16 tables.

Revision ID: 0001
Revises:
Create Date: 2024-12-05

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Users table (no dependencies)
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("password_hash", sa.String(255), nullable=True),
        sa.Column("avatar_url", sa.String(512), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, default=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_users_email", "users", ["email"], unique=True)

    # 2. Folders table (depends on users)
    op.create_table(
        "folders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("parent_folder_id", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, default=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_folder_id"], ["folders.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_folders_owner", "folders", ["owner_id"])
    op.create_index("idx_folders_parent", "folders", ["parent_folder_id"])

    # 3. Workbooks table (depends on users, folders)
    op.create_table(
        "workbooks",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(512), nullable=True, default="Untitled Spreadsheet"),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("folder_id", sa.Integer(), nullable=True),
        sa.Column("active_sheet_id", sa.String(36), nullable=True),
        sa.Column("metadata", sa.Text(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, default=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("idx_workbooks_owner", "workbooks", ["owner_id"])
    op.create_index("idx_workbooks_folder", "workbooks", ["folder_id"])
    op.create_index("idx_workbooks_owner_deleted", "workbooks", ["owner_id", "is_deleted"])

    # 4. Sheets table (depends on workbooks)
    op.create_table(
        "sheets",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(255), nullable=False, default="Sheet1"),
        sa.Column("sheet_index", sa.Integer(), nullable=False, default=0),
        sa.Column("frozen_rows", sa.Integer(), nullable=False, default=0),
        sa.Column("frozen_cols", sa.Integer(), nullable=False, default=0),
        sa.Column("default_row_height", sa.Integer(), nullable=False, default=21),
        sa.Column("default_col_width", sa.Integer(), nullable=False, default=100),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, default=False),
        sa.Column("is_protected", sa.Boolean(), nullable=False, default=False),
        sa.Column("metadata", sa.Text(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, default=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workbook_id", "name", name="uq_sheet_name_per_workbook"),
    )
    op.create_index("idx_sheets_workbook", "sheets", ["workbook_id"])
    op.create_index("idx_sheets_order", "sheets", ["workbook_id", "sheet_index"])

    # 5. Cell formats table (no dependencies, content-addressable)
    op.create_table(
        "cell_formats",
        sa.Column("format_hash", sa.String(64), nullable=False),
        sa.Column("format_data", sa.Text(), nullable=False),
        sa.Column("reference_count", sa.Integer(), nullable=False, default=1),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("format_hash"),
    )

    # 6. Cells table (depends on sheets, cell_formats)
    op.create_table(
        "cells",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("sheet_id", sa.String(36), nullable=False),
        sa.Column("row", sa.Integer(), nullable=False),
        sa.Column("col", sa.Integer(), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("formula", sa.Text(), nullable=True),
        sa.Column("display_value", sa.Text(), nullable=True),
        sa.Column("data_type", sa.String(32), nullable=False, default="string"),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("format_hash", sa.String(64), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("hyperlink", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["sheet_id"], ["sheets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["format_hash"], ["cell_formats.format_hash"]),
    )
    op.create_index("idx_cell_sheet_row_col", "cells", ["sheet_id", "row", "col"], unique=True)
    op.create_index("idx_cell_sheet_row", "cells", ["sheet_id", "row"])
    op.create_index("idx_cell_content_hash", "cells", ["content_hash"])
    op.create_index("idx_cell_format_hash", "cells", ["format_hash"])

    # 7. Row metadata table (depends on sheets, cell_formats)
    op.create_table(
        "row_metadata",
        sa.Column("sheet_id", sa.String(36), nullable=False),
        sa.Column("row", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, default=False),
        sa.Column("format_hash", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("sheet_id", "row"),
        sa.ForeignKeyConstraint(["sheet_id"], ["sheets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["format_hash"], ["cell_formats.format_hash"]),
    )

    # 8. Column metadata table (depends on sheets, cell_formats)
    op.create_table(
        "col_metadata",
        sa.Column("sheet_id", sa.String(36), nullable=False),
        sa.Column("col", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, default=False),
        sa.Column("format_hash", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("sheet_id", "col"),
        sa.ForeignKeyConstraint(["sheet_id"], ["sheets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["format_hash"], ["cell_formats.format_hash"]),
    )

    # 9. Named ranges table (depends on workbooks, sheets)
    op.create_table(
        "named_ranges",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("sheet_id", sa.String(36), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("range_ref", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sheet_id"], ["sheets.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workbook_id", "sheet_id", "name", name="uq_named_range"),
    )
    op.create_index("idx_named_ranges_workbook", "named_ranges", ["workbook_id"])

    # 10. Cell versions table (depends on cells)
    op.create_table(
        "cell_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cell_id", sa.Integer(), nullable=False),
        sa.Column("sheet_id", sa.String(36), nullable=False),
        sa.Column("row", sa.Integer(), nullable=False),
        sa.Column("col", sa.Integer(), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("formula", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("change_type", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["cell_id"], ["cells.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_cell_versions_cell", "cell_versions", ["cell_id"])
    op.create_index("idx_cell_versions_location", "cell_versions", ["sheet_id", "row", "col"])
    op.create_index("idx_cell_versions_time", "cell_versions", ["created_at"])

    # 11. Workbook versions table (depends on workbooks, users)
    op.create_table(
        "workbook_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_auto_save", sa.Boolean(), nullable=True, default=False),
        sa.Column("metadata_snapshot", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("idx_workbook_versions_workbook", "workbook_versions", ["workbook_id"])
    op.create_index(
        "idx_workbook_versions_number", "workbook_versions", ["workbook_id", "version_number"]
    )
    op.create_index("idx_workbook_versions_time", "workbook_versions", ["created_at"])

    # 12. Comments table (depends on workbooks, sheets, users, self-referential)
    op.create_table(
        "comments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("sheet_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("row_start", sa.Integer(), nullable=False),
        sa.Column("col_start", sa.Integer(), nullable=False),
        sa.Column("row_end", sa.Integer(), nullable=True),
        sa.Column("col_end", sa.Integer(), nullable=True),
        sa.Column("cell_ref", sa.String(64), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("is_resolved", sa.Boolean(), nullable=False, default=False),
        sa.Column("parent_comment_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sheet_id"], ["sheets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_comment_id"], ["comments.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_comments_workbook", "comments", ["workbook_id"])
    op.create_index("idx_comments_sheet", "comments", ["sheet_id"])
    op.create_index("idx_comments_cell", "comments", ["sheet_id", "row_start", "col_start"])
    op.create_index("idx_comments_parent", "comments", ["parent_comment_id"])
    op.create_index("idx_comments_user", "comments", ["user_id"])

    # 13. Comment mentions table (depends on comments)
    op.create_table(
        "comment_mentions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("comment_id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=True),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("meta", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["comment_id"], ["comments.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_comment_mentions_comment", "comment_mentions", ["comment_id"])
    op.create_index("idx_comment_mentions_entity", "comment_mentions", ["entity_type", "entity_id"])

    # 14. Workbook shares table (depends on workbooks, users)
    op.create_table(
        "workbook_shares",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("shared_with_user_id", sa.Integer(), nullable=False),
        sa.Column("permission", sa.String(32), nullable=True),
        sa.Column("shared_by", sa.Integer(), nullable=True),
        sa.Column("shared_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_with_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("workbook_id", "shared_with_user_id", name="uq_share_workbook_user"),
    )
    op.create_index("idx_shares_workbook", "workbook_shares", ["workbook_id"])
    op.create_index("idx_shares_user", "workbook_shares", ["shared_with_user_id"])

    # 15. Workbook links table (depends on workbooks, users)
    op.create_table(
        "workbook_links",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("link_token", sa.String(64), nullable=False),
        sa.Column("permission", sa.String(32), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("access_count", sa.Integer(), nullable=False, default=0),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_links_token", "workbook_links", ["link_token"], unique=True)
    op.create_index("idx_links_workbook", "workbook_links", ["workbook_id"])
    op.create_index("idx_links_active", "workbook_links", ["is_active", "expires_at"])

    # 16. User workbook preferences table (depends on users, workbooks)
    op.create_table(
        "user_workbook_preferences",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("workbook_id", sa.String(36), nullable=False),
        sa.Column("preferences", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "workbook_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workbook_id"], ["workbooks.id"], ondelete="CASCADE"),
    )


def downgrade() -> None:
    # Drop tables in reverse order of dependencies
    op.drop_table("user_workbook_preferences")
    op.drop_table("workbook_links")
    op.drop_table("workbook_shares")
    op.drop_table("comment_mentions")
    op.drop_table("comments")
    op.drop_table("workbook_versions")
    op.drop_table("cell_versions")
    op.drop_table("named_ranges")
    op.drop_table("col_metadata")
    op.drop_table("row_metadata")
    op.drop_table("cells")
    op.drop_table("cell_formats")
    op.drop_table("sheets")
    op.drop_table("workbooks")
    op.drop_table("folders")
    op.drop_table("users")
