"""Bookmark API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.bookmark import Bookmark
from app.models.company import Company
from app.schemas.bookmark import BookmarkCreate, BookmarkList, BookmarkResponse

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.get("", response_model=BookmarkList)
def list_bookmarks(db: Session = DbSession) -> BookmarkList:
    """List all bookmarks."""
    bookmarks = (
        db.query(Bookmark)
        .filter(Bookmark.company_id == DEFAULT_COMPANY_ID)
        .order_by(Bookmark.created_at.desc())
        .all()
    )
    return BookmarkList(bookmarks=bookmarks, total=len(bookmarks))


@router.post("", response_model=BookmarkResponse, status_code=201)
def create_bookmark(payload: BookmarkCreate, db: Session = DbSession) -> BookmarkResponse:
    """Save a bookmark."""
    _get_company(db)
    bookmark = Bookmark(
        company_id=DEFAULT_COMPANY_ID,
        label=payload.label,
        href=payload.href,
    )
    db.add(bookmark)
    db.commit()
    db.refresh(bookmark)
    return BookmarkResponse.model_validate(bookmark)


@router.delete("/{bookmark_id}", status_code=204)
def delete_bookmark(bookmark_id: int, db: Session = DbSession) -> None:
    """Delete a bookmark."""
    bookmark = db.query(Bookmark).filter(Bookmark.id == bookmark_id).first()
    if not bookmark:
        raise HTTPException(status_code=404, detail="Bookmark not found")
    db.delete(bookmark)
    db.commit()
