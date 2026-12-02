"""Document service for managing document operations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.block import Block
from app.models.document import Document
from app.models.document_share import DocumentShare
from app.models.user import User
from app.schemas.document import DocumentCreate, DocumentUpdate
from app.utils.id_generator import generate_unique_id


def get_document_by_id(
    db: Session, document_id: int, include_blocks: bool = False
) -> Optional[Document]:
    """Get a document by ID."""
    stmt = select(Document).where(Document.id == document_id)
    if include_blocks:
        stmt = stmt.options(joinedload(Document.blocks))
    result = db.execute(stmt)
    if include_blocks:
        return result.unique().scalar_one_or_none()
    return result.scalar_one_or_none()


def get_documents(
    db: Session,
    owner_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    include_deleted: bool = False,
    current_user_id: Optional[int] = None,
) -> tuple[list[Document], int]:
    """Get documents with pagination and optional filtering.

    If current_user_id is provided and the user is an admin, returns ALL documents.
    Otherwise, filters by owner_id as normal.
    """
    # Check if current user is admin
    is_admin = False
    if current_user_id is not None:
        user = db.execute(select(User).where(User.id == current_user_id)).scalar_one_or_none()
        if user and user.is_admin:
            is_admin = True

    # Build base statement with owner eager loading
    stmt = select(Document).options(joinedload(Document.owner))
    count_stmt = select(func.count()).select_from(Document)

    if not include_deleted:
        stmt = stmt.where(Document.is_deleted.is_(False))
        count_stmt = count_stmt.where(Document.is_deleted.is_(False))

    # If user is admin, show ALL documents (ignore owner_id filter)
    if not is_admin and owner_id is not None:
        stmt = stmt.where(Document.owner_id == owner_id)
        count_stmt = count_stmt.where(Document.owner_id == owner_id)

    # Get total count
    total = db.execute(count_stmt).scalar() or 0

    # Get documents with pagination
    stmt = stmt.order_by(Document.updated_at.desc()).offset(skip).limit(limit)
    result = db.execute(stmt)
    documents = list(result.unique().scalars().all())
    return documents, total


def get_documents_by_name(
    db: Session,
    document_name: str,
    owner_id: Optional[int] = None,
    include_blocks: bool = False,
    include_deleted: bool = False,
) -> list[Document]:
    """Get all documents with a specific name (title).

    Since document names are not unique in the system, this can return multiple documents.

    Args:
        db: Database session
        document_name: The title/name of the document to search for
        owner_id: Optional filter by owner ID
        include_blocks: Whether to include document blocks
        include_deleted: Whether to include soft-deleted documents

    Returns:
        List of documents matching the given name
    """
    stmt = select(Document).where(Document.title == document_name)

    if include_blocks:
        stmt = stmt.options(joinedload(Document.blocks))

    if not include_deleted:
        stmt = stmt.where(Document.is_deleted.is_(False))

    if owner_id is not None:
        stmt = stmt.where(Document.owner_id == owner_id)

    stmt = stmt.order_by(Document.updated_at.desc())

    result = db.execute(stmt)
    if include_blocks:
        return list(result.unique().scalars().all())
    return list(result.scalars().all())


def get_documents_shared_with_user(
    db: Session, user_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[Document], int]:
    """Get documents shared with a user."""
    # Build statement with join
    stmt = (
        select(Document)
        .join(DocumentShare, Document.id == DocumentShare.document_id)
        .where(and_(DocumentShare.shared_with_user_id == user_id, Document.is_deleted.is_(False)))
    )

    # Count statement
    count_stmt = (
        select(func.count())
        .select_from(Document)
        .join(DocumentShare, Document.id == DocumentShare.document_id)
        .where(and_(DocumentShare.shared_with_user_id == user_id, Document.is_deleted.is_(False)))
    )

    total = db.execute(count_stmt).scalar() or 0

    # Get documents with pagination
    stmt = stmt.order_by(Document.updated_at.desc()).offset(skip).limit(limit)
    result = db.execute(stmt)
    documents = list(result.unique().scalars().all())
    return documents, total


def get_user_permission(db: Session, document: Document, user_id: int) -> Optional[str]:
    """Access a user has to a document: 'owner', the share's permission ('edit', 'view',
    'comment'), or None. Admins are treated as owners (same rule as the document list)."""
    if document.owner_id == user_id:
        return "owner"
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user and user.is_admin:
        return "owner"
    share = db.execute(
        select(DocumentShare).where(
            and_(
                DocumentShare.document_id == document.id,
                DocumentShare.shared_with_user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if share is None:
        return None
    return share.permission or "view"


def create_document(db: Session, document_data: DocumentCreate) -> Document:
    """Create a new document."""

    # Generate unique random ID
    def check_exists(id_to_check: int) -> bool:
        return (
            db.execute(select(Document).where(Document.id == id_to_check)).scalar_one_or_none()
            is not None
        )

    new_id = generate_unique_id(check_exists)

    document = Document(**document_data.model_dump(), id=new_id)
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def update_document(
    db: Session, document_id: int, document_data: DocumentUpdate
) -> Optional[Document]:
    """Update a document."""
    document = get_document_by_id(db, document_id)
    if not document:
        return None

    update_dict = document_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(document, field, value)

    db.commit()
    db.refresh(document)
    return document


def update_last_accessed(db: Session, document_id: int) -> Optional[Document]:
    """Update the last accessed time for a document."""
    document = get_document_by_id(db, document_id)
    if not document:
        return None

    # Opening a document is not a modification. Document.updated_at has an ORM
    # onupdate hook that fires on ANY row UPDATE, so pin it to its current value
    # explicitly; otherwise every open made the document look "modified now".
    db.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(
            last_accessed_at=datetime.now(timezone.utc),
            updated_at=Document.updated_at,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    db.refresh(document)
    return document


def soft_delete_document(db: Session, document_id: int, deleted_by: int) -> Optional[Document]:
    """Soft delete a document."""
    document = get_document_by_id(db, document_id)
    if not document:
        return None

    document.is_deleted = True
    document.deleted_at = datetime.now(timezone.utc)
    document.deleted_by = deleted_by

    db.commit()
    db.refresh(document)
    return document


def restore_document(db: Session, document_id: int) -> Optional[Document]:
    """Restore a soft-deleted document."""
    document = get_document_by_id(db, document_id)
    if not document:
        return None

    document.is_deleted = False
    document.deleted_at = None
    document.deleted_by = None

    db.commit()
    db.refresh(document)
    return document


def delete_document(db: Session, document_id: int, deleted_by: int) -> Optional[Document]:
    """Soft delete a document. If already deleted, return unchanged to preserve audit history."""
    document = get_document_by_id(db, document_id)
    if not document:
        return None
    if document.deleted_at is not None:
        return document
    return soft_delete_document(db, document_id, deleted_by)


def duplicate_document(
    db: Session,
    document_id: int,
    new_owner_id: Optional[int] = None,
    new_title: Optional[str] = None,
) -> Optional[Document]:
    """
    Create a copy of an existing document with all its blocks.

    Args:
        db: Database session
        document_id: ID of document to duplicate
        new_owner_id: Owner of the new document (defaults to original owner)
        new_title: Title for the new document (defaults to "Copy of {original_title}")

    Returns:
        New document with copied blocks, or None if original not found
    """
    # Get original document with blocks
    original_doc = get_document_by_id(db, document_id, include_blocks=True)
    if not original_doc:
        return None

    # Generate unique random ID for new document
    def check_exists(id_to_check: int) -> bool:
        return (
            db.execute(select(Document).where(Document.id == id_to_check)).scalar_one_or_none()
            is not None
        )

    new_id = generate_unique_id(check_exists)

    # Create new document with copied data
    new_doc = Document(
        id=new_id,
        title=new_title or f"Copy of {original_doc.title}",
        owner_id=new_owner_id or original_doc.owner_id,
        folder_id=original_doc.folder_id,
        metadata_=original_doc.metadata_,
        is_deleted=False,
        deleted_at=None,
        deleted_by=None,
    )
    db.add(new_doc)
    db.flush()  # Get new_doc.id without committing

    # Copy all blocks from original document
    if original_doc.blocks:
        for original_block in original_doc.blocks:
            if not original_block.is_deleted:  # Only copy non-deleted blocks
                new_block = Block(
                    document_id=new_doc.id,
                    block_type=original_block.block_type,
                    block_index=original_block.block_index,
                    page_number=original_block.page_number,
                    content=original_block.content,
                    content_hash=original_block.content_hash,
                    is_deleted=False,
                )
                db.add(new_block)

    db.commit()
    db.refresh(new_doc)
    return new_doc
