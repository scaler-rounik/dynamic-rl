"""Update dbchangelog schema with new fields and rowid tracking

Revision ID: b2c3d4e5f6g7
Revises: a1b2c3d4e5f6
Create Date: 2025-01-08 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6g7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add new columns to dbchangelog and update triggers with rowid tracking."""

    # ========================================================================
    # ADD NEW COLUMNS TO DBCHANGELOG TABLE
    # Note: SQLite doesn't support complex default expressions in ALTER TABLE,
    # so we add columns without defaults and populate them afterward.
    # ========================================================================

    # Change metadata columns
    op.add_column('dbchangelog', sa.Column('change_id', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('author', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('filename', sa.Text(), nullable=True))

    # Execution info - add date_executed without default (SQLite limitation)
    op.add_column('dbchangelog', sa.Column('date_executed', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('order_executed', sa.Integer(), nullable=True))

    # Description and classification
    op.add_column('dbchangelog', sa.Column('description', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('tag', sa.Text(), nullable=True))

    # Technical metadata
    op.add_column('dbchangelog', sa.Column('checksum', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('deployment_id', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('rollback_sql', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('liquibase_version', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('contexts', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('labels', sa.Text(), nullable=True))

    # Timestamps - add without default (SQLite limitation)
    op.add_column('dbchangelog', sa.Column('created_at', sa.Text(), nullable=True))
    op.add_column('dbchangelog', sa.Column('updated_at', sa.Text(), nullable=True))

    # Rowid for details object
    op.add_column('dbchangelog', sa.Column('rowid', sa.Text(), nullable=True))

    # Migrate existing changed_at data to date_executed and set timestamps
    op.execute("UPDATE dbchangelog SET date_executed = changed_at WHERE date_executed IS NULL")
    op.execute("UPDATE dbchangelog SET created_at = changed_at WHERE created_at IS NULL")
    op.execute("UPDATE dbchangelog SET updated_at = changed_at WHERE updated_at IS NULL")
    op.execute("UPDATE dbchangelog SET tag = 'audit' WHERE tag IS NULL")

    # Create new index for date_executed
    op.create_index('ix_dbchangelog_date_executed', 'dbchangelog', ['date_executed'], unique=False)

    # ========================================================================
    # DROP OLD TRIGGERS AND CREATE NEW ONES WITH ROWID
    # ========================================================================

    # Drop all existing triggers first
    op.execute("DROP TRIGGER IF EXISTS users_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS users_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS users_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_delete_trigger")

    # ========================================================================
    # USERS TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS users_insert_trigger
        AFTER INSERT ON users
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'users',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'email', NEW.email,
                    'name', NEW.name,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now'),
                'audit',
                'Insert into users table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS users_update_trigger
        AFTER UPDATE ON users
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'users',
                'UPDATE',
                CAST(NEW.id AS TEXT),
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
                datetime('now'),
                'audit',
                'Update in users table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS users_delete_trigger
        AFTER DELETE ON users
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'users',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'email', OLD.email,
                    'name', OLD.name,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from users table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # DOCUMENTS TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_insert_trigger
        AFTER INSERT ON documents
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'documents',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'title', NEW.title,
                    'owner_id', NEW.owner_id,
                    'folder_id', NEW.folder_id,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now'),
                'audit',
                'Insert into documents table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_update_trigger
        AFTER UPDATE ON documents
        FOR EACH ROW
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
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_delete_trigger
        AFTER DELETE ON documents
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'documents',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'title', OLD.title,
                    'owner_id', OLD.owner_id,
                    'folder_id', OLD.folder_id,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from documents table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # FOLDERS TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS folders_insert_trigger
        AFTER INSERT ON folders
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'folders',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'name', NEW.name,
                    'owner_id', NEW.owner_id,
                    'parent_folder_id', NEW.parent_folder_id,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now'),
                'audit',
                'Insert into folders table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS folders_update_trigger
        AFTER UPDATE ON folders
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'folders',
                'UPDATE',
                CAST(NEW.id AS TEXT),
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
                datetime('now'),
                'audit',
                'Update in folders table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS folders_delete_trigger
        AFTER DELETE ON folders
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'folders',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'name', OLD.name,
                    'owner_id', OLD.owner_id,
                    'parent_folder_id', OLD.parent_folder_id,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from folders table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # BLOCKS TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS blocks_insert_trigger
        AFTER INSERT ON blocks
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'blocks',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'block_type', NEW.block_type,
                    'block_index', NEW.block_index,
                    'is_deleted', NEW.is_deleted
                ),
                datetime('now'),
                'audit',
                'Insert into blocks table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS blocks_update_trigger
        AFTER UPDATE ON blocks
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'blocks',
                'UPDATE',
                CAST(NEW.id AS TEXT),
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
                datetime('now'),
                'audit',
                'Update in blocks table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS blocks_delete_trigger
        AFTER DELETE ON blocks
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'blocks',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'block_type', OLD.block_type,
                    'block_index', OLD.block_index,
                    'is_deleted', OLD.is_deleted
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from blocks table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # COMMENTS TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS comments_insert_trigger
        AFTER INSERT ON comments
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'comments',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'user_id', NEW.user_id,
                    'content', NEW.content,
                    'is_resolved', NEW.is_resolved
                ),
                datetime('now'),
                'audit',
                'Insert into comments table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS comments_update_trigger
        AFTER UPDATE ON comments
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'comments',
                'UPDATE',
                CAST(NEW.id AS TEXT),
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
                datetime('now'),
                'audit',
                'Update in comments table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS comments_delete_trigger
        AFTER DELETE ON comments
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'comments',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'user_id', OLD.user_id,
                    'content', OLD.content,
                    'is_resolved', OLD.is_resolved
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from comments table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # DOCUMENT_SHARES TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_shares_insert_trigger
        AFTER INSERT ON document_shares
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'document_shares',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'shared_with_user_id', NEW.shared_with_user_id,
                    'permission', NEW.permission,
                    'shared_by', NEW.shared_by
                ),
                datetime('now'),
                'audit',
                'Insert into document_shares table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_shares_update_trigger
        AFTER UPDATE ON document_shares
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'document_shares',
                'UPDATE',
                CAST(NEW.id AS TEXT),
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
                datetime('now'),
                'audit',
                'Update in document_shares table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_shares_delete_trigger
        AFTER DELETE ON document_shares
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'document_shares',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'shared_with_user_id', OLD.shared_with_user_id,
                    'permission', OLD.permission,
                    'shared_by', OLD.shared_by
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from document_shares table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    # ========================================================================
    # DOCUMENT_LINKS TABLE TRIGGERS (with rowid)
    # ========================================================================

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_links_insert_trigger
        AFTER INSERT ON document_links
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'document_links',
                'INSERT',
                CAST(NEW.id AS TEXT),
                NULL,
                json_object(
                    'id', NEW.id,
                    'document_id', NEW.document_id,
                    'link_token', NEW.link_token,
                    'permission', NEW.permission,
                    'is_active', NEW.is_active,
                    'created_by', NEW.created_by
                ),
                datetime('now'),
                'audit',
                'Insert into document_links table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_links_update_trigger
        AFTER UPDATE ON document_links
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'document_links',
                'UPDATE',
                CAST(NEW.id AS TEXT),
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
                datetime('now'),
                'audit',
                'Update in document_links table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)

    op.execute("""
        CREATE TRIGGER IF NOT EXISTS document_links_delete_trigger
        AFTER DELETE ON document_links
        FOR EACH ROW
        BEGIN
            INSERT INTO dbchangelog (table_name, operation, rowid, old_data, new_data, date_executed, tag, description, created_at, updated_at)
            VALUES (
                'document_links',
                'DELETE',
                CAST(OLD.id AS TEXT),
                json_object(
                    'id', OLD.id,
                    'document_id', OLD.document_id,
                    'link_token', OLD.link_token,
                    'permission', OLD.permission,
                    'is_active', OLD.is_active,
                    'created_by', OLD.created_by
                ),
                NULL,
                datetime('now'),
                'audit',
                'Delete from document_links table',
                datetime('now'),
                datetime('now')
            );
        END;
    """)


def downgrade() -> None:
    """Remove new columns and revert triggers."""

    # Drop all new triggers
    op.execute("DROP TRIGGER IF EXISTS users_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS users_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS users_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS documents_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS folders_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS blocks_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS comments_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_shares_delete_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_insert_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_update_trigger")
    op.execute("DROP TRIGGER IF EXISTS document_links_delete_trigger")

    # Drop new index
    op.drop_index('ix_dbchangelog_date_executed', table_name='dbchangelog')

    # Drop new columns
    op.drop_column('dbchangelog', 'rowid')
    op.drop_column('dbchangelog', 'updated_at')
    op.drop_column('dbchangelog', 'created_at')
    op.drop_column('dbchangelog', 'labels')
    op.drop_column('dbchangelog', 'contexts')
    op.drop_column('dbchangelog', 'liquibase_version')
    op.drop_column('dbchangelog', 'rollback_sql')
    op.drop_column('dbchangelog', 'deployment_id')
    op.drop_column('dbchangelog', 'checksum')
    op.drop_column('dbchangelog', 'tag')
    op.drop_column('dbchangelog', 'description')
    op.drop_column('dbchangelog', 'order_executed')
    op.drop_column('dbchangelog', 'date_executed')
    op.drop_column('dbchangelog', 'filename')
    op.drop_column('dbchangelog', 'author')
    op.drop_column('dbchangelog', 'change_id')

    # Recreate old triggers (would need to be done manually or by re-running previous migration)
