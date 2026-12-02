"""Bookmark service for managing bookmark operations."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.bookmark import Bookmark
from app.schemas.bookmark import BookmarkCreate, BookmarkUpdate


def get_bookmark_by_id(db: Session, bookmark_id: int) -> Optional[Bookmark]:
    """Get a bookmark by ID."""
    stmt = select(Bookmark).where(Bookmark.id == bookmark_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_bookmarks_by_document(
    db: Session, document_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[Bookmark], int]:
    """Get all bookmarks for a document."""
    count_stmt = (
        select(func.count()).select_from(Bookmark).where(Bookmark.document_id == document_id)
    )
    total = db.execute(count_stmt).scalar() or 0

    stmt = (
        select(Bookmark)
        .where(Bookmark.document_id == document_id)
        .order_by(Bookmark.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = db.execute(stmt)
    bookmarks = list(result.scalars().all())
    return bookmarks, total


def get_bookmark_by_name(db: Session, document_id: int, name: str) -> Optional[Bookmark]:
    """Get a bookmark by name within a document."""
    stmt = select(Bookmark).where(Bookmark.document_id == document_id, Bookmark.name == name)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def create_bookmark(db: Session, bookmark_data: BookmarkCreate) -> Bookmark:
    """Create a new bookmark."""
    bookmark = Bookmark(**bookmark_data.model_dump())
    db.add(bookmark)
    db.commit()
    db.refresh(bookmark)
    return bookmark


def update_bookmark(
    db: Session, bookmark_id: int, bookmark_data: BookmarkUpdate
) -> Optional[Bookmark]:
    """Update a bookmark."""
    bookmark = get_bookmark_by_id(db, bookmark_id)
    if not bookmark:
        return None

    update_dict = bookmark_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(bookmark, field, value)

    db.commit()
    db.refresh(bookmark)
    return bookmark


def delete_bookmark(db: Session, bookmark_id: int) -> bool:
    """Delete a bookmark."""
    bookmark = get_bookmark_by_id(db, bookmark_id)
    if not bookmark:
        return False

    db.delete(bookmark)
    db.commit()
    return True
