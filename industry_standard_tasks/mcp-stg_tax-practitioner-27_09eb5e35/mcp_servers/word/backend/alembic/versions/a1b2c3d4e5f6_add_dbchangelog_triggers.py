"""Add database triggers for automatic changelog tracking

Revision ID: a1b2c3d4e5f6
Revises: 0bcec979e6dc
Create Date: 2025-12-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '0bcec979e6dc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create triggers for automatic changelog tracking on key tables."""

    # ========================================================================
    # USERS TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS users_insert_trigger
        AFTER INSERT ON users
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'users',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'email', NEW.email,
                    'name', NEW.name,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS users_update_trigger
        AFTER UPDATE ON users
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'users',
                'UPDATE',
                json_object(
                    'id', OLD.id,
                    'email', OLD.email,
                    'name', OLD.name,
                    'is_deleted', OLD.is_deleted
                ),
                json_object(
                    'id', NEW.id,
                    'email', NEW.email,
                    'name', NEW.name,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS users_delete_trigger
        AFTER DELETE ON users
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'users',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'email', OLD.email,
                    'name', OLD.name,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # DOCUMENTS TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_insert_trigger
        AFTER INSERT ON documents
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'documents',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'title', NEW.title,
                    'owner_id', NEW.owner_id,
                    'folder_id', NEW.folder_id,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_update_trigger
        AFTER UPDATE ON documents
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'documents',
                'UPDATE',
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
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_delete_trigger
        AFTER DELETE ON documents
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'documents',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'title', OLD.title,
                    'owner_id', OLD.owner_id,
                    'folder_id', OLD.folder_id,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # FOLDERS TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS folders_insert_trigger
        AFTER INSERT ON folders
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'folders',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'name', NEW.name,
                    'owner_id', NEW.owner_id,
                    'parent_folder_id', NEW.parent_folder_id,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS folders_update_trigger
        AFTER UPDATE ON folders
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'folders',
                'UPDATE',
                json_object(
                    'id', OLD.id,
                    'name', OLD.name,
                    'owner_id', OLD.owner_id,
                    'parent_folder_id', OLD.parent_folder_id,
                    'is_deleted', OLD.is_deleted
                ),
                json_object(
                    'id', NEW.id,
                    'name', NEW.name,
                    'owner_id', NEW.owner_id,
                    'parent_folder_id', NEW.parent_folder_id,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS folders_delete_trigger
        AFTER DELETE ON folders
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'folders',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'name', OLD.name,
                    'owner_id', OLD.owner_id,
                    'parent_folder_id', OLD.parent_folder_id,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # BLOCKS TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS blocks_insert_trigger
        AFTER INSERT ON blocks
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'blocks',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'block_type', NEW.block_type,
                    'block_index', NEW.block_index,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS blocks_update_trigger
        AFTER UPDATE ON blocks
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'blocks',
                'UPDATE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'block_type', OLD.block_type,
                    'block_index', OLD.block_index,
                    'is_deleted', OLD.is_deleted
                ),
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'block_type', NEW.block_type,
                    'block_index', NEW.block_index,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS blocks_delete_trigger
        AFTER DELETE ON blocks
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'blocks',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'block_type', OLD.block_type,
                    'block_index', OLD.block_index,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # COMMENTS TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS comments_insert_trigger
        AFTER INSERT ON comments
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'comments',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'user_id', NEW.user_id,
                    'content', NEW.content,
                    'is_resolved', NEW.is_resolved
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS comments_update_trigger
        AFTER UPDATE ON comments
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'comments',
                'UPDATE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'user_id', OLD.user_id,
                    'content', OLD.content,
                    'is_resolved', OLD.is_resolved
                ),
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'user_id', NEW.user_id,
                    'content', NEW.content,
                    'is_resolved', NEW.is_resolved
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS comments_delete_trigger
        AFTER DELETE ON comments
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'comments',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'user_id', OLD.user_id,
                    'content', OLD.content,
                    'is_resolved', OLD.is_resolved
                ),
                NULL,
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # DOCUMENT_SHARES TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_shares_insert_trigger
        AFTER INSERT ON document_shares
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'document_shares',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'shared_with_user_id', NEW.shared_with_user_id,
                    'permission', NEW.permission,
                    'shared_by', NEW.shared_by
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_shares_update_trigger
        AFTER UPDATE ON document_shares
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'document_shares',
                'UPDATE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'shared_with_user_id', OLD.shared_with_user_id,
                    'permission', OLD.permission,
                    'shared_by', OLD.shared_by
                ),
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'shared_with_user_id', NEW.shared_with_user_id,
                    'permission', NEW.permission,
                    'shared_by', NEW.shared_by
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_shares_delete_trigger
        AFTER DELETE ON document_shares
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'document_shares',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'shared_with_user_id', OLD.shared_with_user_id,
                    'permission', OLD.permission,
                    'shared_by', OLD.shared_by
                ),
                NULL,
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # DOCUMENT_LINKS TABLE TRIGGERS
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_links_insert_trigger
        AFTER INSERT ON document_links
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'document_links',
                'INSERT',
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'link_token', NEW.link_token,
                    'permission', NEW.permission,
                    'is_active', NEW.is_active,
                    'created_by', NEW.created_by
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_links_update_trigger
        AFTER UPDATE ON document_links
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'document_links',
                'UPDATE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'link_token', OLD.link_token,
                    'permission', OLD.permission,
                    'is_active', OLD.is_active,
                    'created_by', OLD.created_by
                ),
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'link_token', NEW.link_token,
                    'permission', NEW.permission,
                    'is_active', NEW.is_active,
                    'created_by', NEW.created_by
                ),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_links_delete_trigger
        AFTER DELETE ON document_links
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, old_data, new_data, changed_at)
            VALUES (
                'document_links',
                'DELETE',
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'link_token', OLD.link_token,
                    'permission', OLD.permission,
                    'is_active', OLD.is_active,
                    'created_by', OLD.created_by
                ),
                NULL,
                datetime('now')
            );
        END;
    """)


def downgrade() -> None:
    """Drop all changelog triggers."""

    # Users triggers
    op.execute("DROP TRIGGER IF EXISTS users_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS users_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS users_delete_trigger")

    # Documents triggers
    op.execute("DROP TRIGGER IF EXISTS documents_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_delete_trigger")

    # Folders triggers
    op.execute("DROP TRIGGER IF EXISTS folders_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_delete_trigger")

    # Blocks triggers
    op.execute("DROP TRIGGER IF EXISTS blocks_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_delete_trigger")

    # Comments triggers
    op.execute("DROP TRIGGER IF EXISTS comments_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_delete_trigger")

    # Document shares triggers
    op.execute("DROP TRIGGER IF EXISTS document_shares_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_delete_trigger")

    # Document links triggers
    op.execute("DROP TRIGGER IF EXISTS document_links_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_delete_trigger")
