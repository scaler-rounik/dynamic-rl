"""Do not log document opens (last_accessed_at-only updates) in dbchangelog

Revision ID: c3d4e5f6g7h8
Revises: b2c3d4e5f6g7
Create Date: 2026-10-02 12:00:00.000000

Opening a document records documents.last_accessed_at ("Recent" list). The
documents update trigger fired on every row UPDATE, so each open logged an
UPDATE whose old and new data were identical, as if the document had been
modified. The trigger now only fires when a column other than
last_accessed_at changes (title, folder, settings/metadata, updated_at, ...).
"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6g7h8'
down_revision: str | None = 'b2c3d4e5f6g7'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_TRIGGER_BODY = """
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'documents',
                'UPDATE',
                CAST(NEW.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'title', OLD.title,
                    'owner_id', OLD.owner_id,
                    'folder_id', OLD.folder_id,
                    'is_deleted', OLD.is_deleted
                ),
                json_object(
                    'id', NEW.id,
                    'title', NEW.title,
                    'owner_id', NEW.owner_id,
                    'folder_id', NEW.folder_id,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now'),
                'audit',
                'Update in documents table',
                datetime('now'),
                datetime('now')
            );
        END;
"""


def upgrade() -> None:
    """Skip the documents update trigger when only last_accessed_at changed."""
    op.execute("DROP TRIGGER IF EXISTS documents_update_trigger")
    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_update_trigger
        AFTER UPDATE ON documents
        FOR EACH ROW
        WHEN OLD.id IS NOT NEW.id
            OR OLD.title IS NOT NEW.title
            OR OLD.owner_id IS NOT NEW.owner_id
            OR OLD.folder_id IS NOT NEW.folder_id
            OR OLD.created_at IS NOT NEW.created_at
            OR OLD.updated_at IS NOT NEW.updated_at
            OR OLD.is_deleted IS NOT NEW.is_deleted
            OR OLD.deleted_at IS NOT NEW.deleted_at
            OR OLD.deleted_by IS NOT NEW.deleted_by
            OR OLD.metadata IS NOT NEW.metadata
    """ + _TRIGGER_BODY)


def downgrade() -> None:
    """Restore the unconditional documents update trigger."""
    op.execute("DROP TRIGGER IF EXISTS documents_update_trigger")
    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_update_trigger
        AFTER UPDATE ON documents
        FOR EACH ROW
    """ + _TRIGGER_BODY)
