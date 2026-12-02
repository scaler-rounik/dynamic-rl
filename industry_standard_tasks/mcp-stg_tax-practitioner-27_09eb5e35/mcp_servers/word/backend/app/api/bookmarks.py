"""Bookmark API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.bookmark import (
    BookmarkCreate,
    BookmarkListResponse,
    BookmarkResponse,
    BookmarkUpdate,
)
from app.services import bookmark_service

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])


@router.get("/document/{document_id}", response_model=BookmarkListResponse)
def list_bookmarks_by_document(
    document_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> BookmarkListResponse:
    """List all bookmarks for a document."""
    bookmarks, total = bookmark_service.get_bookmarks_by_document(
        db, document_id, skip=skip, limit=limit
    )
    return BookmarkListResponse(
        bookmarks=[BookmarkResponse.model_validate(bookmark) for bookmark in bookmarks], total=total
    )


@router.get("/{bookmark_id}", response_model=BookmarkResponse)
def get_bookmark(
    bookmark_id: int,
    db: Session = Depends(get_db),
) -> BookmarkResponse:
    """Get a bookmark by ID."""
    bookmark = bookmark_service.get_bookmark_by_id(db, bookmark_id)
    if not bookmark:
        raise HTTPException(status_code=404, detail="Bookmark not found")
    return BookmarkResponse.model_validate(bookmark)


@router.post("", response_model=BookmarkResponse, status_code=201)
def create_bookmark(
    bookmark_data: BookmarkCreate,
    db: Session = Depends(get_db),
) -> BookmarkResponse:
    """Create a new bookmark."""
    bookmark = bookmark_service.create_bookmark(db, bookmark_data)
    return BookmarkResponse.model_validate(bookmark)


@router.patch("/{bookmark_id}", response_model=BookmarkResponse)
def update_bookmark(
    bookmark_id: int,
    bookmark_data: BookmarkUpdate,
    db: Session = Depends(get_db),
) -> BookmarkResponse:
    """Update a bookmark."""
    bookmark = bookmark_service.update_bookmark(db, bookmark_id, bookmark_data)
    if not bookmark:
        raise HTTPException(status_code=404, detail="Bookmark not found")
    return BookmarkResponse.model_validate(bookmark)


@router.delete("/{bookmark_id}")
def delete_bookmark(
    bookmark_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Delete a bookmark."""
    success = bookmark_service.delete_bookmark(db, bookmark_id)
    if not success:
        raise HTTPException(status_code=404, detail="Bookmark not found")
    return {"message": "Bookmark deleted successfully"}
