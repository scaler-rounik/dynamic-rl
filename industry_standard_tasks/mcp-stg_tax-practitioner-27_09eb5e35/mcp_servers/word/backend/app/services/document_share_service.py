"""Document share service for managing document sharing operations."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.document_share import DocumentShare
from app.schemas.document_share import DocumentShareCreate, DocumentShareUpdate


def get_share_by_id(db: Session, share_id: int) -> Optional[DocumentShare]:
    """Get a document share by ID."""
    stmt = select(DocumentShare).where(DocumentShare.id == share_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_shares_by_document(
    db: Session, document_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[DocumentShare], int]:
    """Get all shares for a document."""
    count_stmt = (
        select(func.count())
        .select_from(DocumentShare)
        .where(DocumentShare.document_id == document_id)
    )
    total = db.execute(count_stmt).scalar() or 0

    stmt = (
        select(DocumentShare)
        .where(DocumentShare.document_id == document_id)
        .order_by(DocumentShare.shared_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = db.execute(stmt)
    shares = list(result.scalars().all())
    return shares, total


def get_shares_with_users(
    db: Session, document_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[DocumentShare], int]:
    """Get shares for a document with user data eagerly loaded."""
    count_stmt = (
        select(func.count())
        .select_from(DocumentShare)
        .where(DocumentShare.document_id == document_id)
    )
    total = db.execute(count_stmt).scalar() or 0

    stmt = (
        select(DocumentShare)
        .options(
            joinedload(DocumentShare.shared_with_user),
            joinedload(DocumentShare.shared_by_user),
        )
        .where(DocumentShare.document_id == document_id)
        .order_by(DocumentShare.shared_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = db.execute(stmt)
    shares = list(result.unique().scalars().all())
    return shares, total


def get_shares_for_user(
    db: Session, user_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[DocumentShare], int]:
    """Get all documents shared with a user."""
    count_stmt = (
        select(func.count())
        .select_from(DocumentShare)
        .where(DocumentShare.shared_with_user_id == user_id)
    )
    total = db.execute(count_stmt).scalar() or 0

    stmt = (
        select(DocumentShare)
        .where(DocumentShare.shared_with_user_id == user_id)
        .order_by(DocumentShare.shared_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = db.execute(stmt)
    shares = list(result.scalars().all())
    return shares, total


def get_share_for_user_document(
    db: Session, document_id: int, user_id: int
) -> Optional[DocumentShare]:
    """Get a specific share for a user and document."""
    stmt = select(DocumentShare).where(
        and_(DocumentShare.document_id == document_id, DocumentShare.shared_with_user_id == user_id)
    )
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def create_share(db: Session, share_data: DocumentShareCreate) -> DocumentShare:
    """Create a new document share."""
    # Check if share already exists
    existing = get_share_for_user_document(
        db, share_data.document_id, share_data.shared_with_user_id
    )

    if existing:
        # Update existing share
        existing.permission = share_data.permission
        existing.shared_by = share_data.shared_by
        db.commit()
        db.refresh(existing)
        return existing

    share = DocumentShare(**share_data.model_dump())
    db.add(share)
    db.commit()
    db.refresh(share)
    return share


def update_share(
    db: Session, share_id: int, share_data: DocumentShareUpdate
) -> Optional[DocumentShare]:
    """Update a document share."""
    share = get_share_by_id(db, share_id)
    if not share:
        return None

    update_dict = share_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(share, field, value)

    db.commit()
    db.refresh(share)
    return share


def delete_share(db: Session, share_id: int) -> bool:
    """Delete a document share."""
    share = get_share_by_id(db, share_id)
    if not share:
        return False

    db.delete(share)
    db.commit()
    return True


def revoke_user_access(db: Session, document_id: int, user_id: int) -> bool:
    """Revoke a user's access to a document."""
    share = get_share_for_user_document(db, document_id, user_id)
    if not share:
        return False

    db.delete(share)
    db.commit()
    return True
