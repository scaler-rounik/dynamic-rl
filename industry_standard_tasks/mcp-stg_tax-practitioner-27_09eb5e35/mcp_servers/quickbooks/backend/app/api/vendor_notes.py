"""API endpoints for vendor notes and comments."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.models.vendor_note import VendorNote, VendorNoteComment
from app.schemas.vendor_note import (
    VendorNoteCommentCreate,
    VendorNoteCommentResponse,
    VendorNoteCreate,
    VendorNoteListResponse,
    VendorNoteResponse,
    VendorNoteUpdate,
)

router = APIRouter(prefix="/vendors", tags=["vendor-notes"])


@router.get("/{vendor_id}/notes", response_model=VendorNoteListResponse)
def list_vendor_notes(
    vendor_id: int,
    starred_only: bool = False,
    db: Session = DbSession,
) -> VendorNoteListResponse:
    """List all notes for a vendor, newest first."""
    query = (
        db.query(VendorNote)
        .options(joinedload(VendorNote.comments))
        .filter(VendorNote.vendor_id == vendor_id)
    )
    if starred_only:
        query = query.filter(VendorNote.starred.is_(True))
    query = query.order_by(VendorNote.created_at.desc())
    notes = query.all()
    return VendorNoteListResponse(
        notes=[VendorNoteResponse.model_validate(n) for n in notes],
        total=len(notes),
    )


@router.post("/{vendor_id}/notes", response_model=VendorNoteResponse, status_code=201)
def create_vendor_note(
    vendor_id: int,
    payload: VendorNoteCreate,
    db: Session = DbSession,
) -> VendorNoteResponse:
    """Create a new note for a vendor."""
    note = VendorNote(
        vendor_id=vendor_id,
        title=payload.title,
        body=payload.body,
        author=payload.author,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return VendorNoteResponse.model_validate(note)


@router.patch("/{vendor_id}/notes/{note_id}", response_model=VendorNoteResponse)
def update_vendor_note(
    vendor_id: int,
    note_id: int,
    payload: VendorNoteUpdate,
    db: Session = DbSession,
) -> VendorNoteResponse:
    """Update a vendor note (title, body, or starred)."""
    note = (
        db.query(VendorNote)
        .options(joinedload(VendorNote.comments))
        .filter(VendorNote.vendor_id == vendor_id, VendorNote.id == note_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(note, key, value)
    db.commit()
    db.refresh(note)
    return VendorNoteResponse.model_validate(note)


@router.delete("/{vendor_id}/notes/{note_id}", status_code=204)
def delete_vendor_note(
    vendor_id: int,
    note_id: int,
    db: Session = DbSession,
) -> None:
    """Delete a vendor note and its comments."""
    note = (
        db.query(VendorNote)
        .filter(VendorNote.vendor_id == vendor_id, VendorNote.id == note_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(note)
    db.commit()


@router.post(
    "/{vendor_id}/notes/{note_id}/comments",
    response_model=VendorNoteCommentResponse,
    status_code=201,
)
def create_comment(
    vendor_id: int,
    note_id: int,
    payload: VendorNoteCommentCreate,
    db: Session = DbSession,
) -> VendorNoteCommentResponse:
    """Add a comment to a vendor note."""
    note = (
        db.query(VendorNote)
        .filter(VendorNote.vendor_id == vendor_id, VendorNote.id == note_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    comment = VendorNoteComment(
        note_id=note_id,
        author=payload.author,
        text=payload.text,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return VendorNoteCommentResponse.model_validate(comment)


@router.patch(
    "/{vendor_id}/notes/{note_id}/comments/{comment_id}",
    response_model=VendorNoteCommentResponse,
)
def update_comment(
    vendor_id: int,
    note_id: int,
    comment_id: int,
    payload: VendorNoteCommentCreate,
    db: Session = DbSession,
) -> VendorNoteCommentResponse:
    """Update a comment's text."""
    comment = (
        db.query(VendorNoteComment)
        .join(VendorNote)
        .filter(
            VendorNote.vendor_id == vendor_id,
            VendorNoteComment.note_id == note_id,
            VendorNoteComment.id == comment_id,
        )
        .first()
    )
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    comment.text = payload.text
    db.commit()
    db.refresh(comment)
    return VendorNoteCommentResponse.model_validate(comment)


@router.delete(
    "/{vendor_id}/notes/{note_id}/comments/{comment_id}",
    status_code=204,
)
def delete_comment(
    vendor_id: int,
    note_id: int,
    comment_id: int,
    db: Session = DbSession,
) -> None:
    """Delete a comment."""
    comment = (
        db.query(VendorNoteComment)
        .join(VendorNote)
        .filter(
            VendorNote.vendor_id == vendor_id,
            VendorNoteComment.note_id == note_id,
            VendorNoteComment.id == comment_id,
        )
        .first()
    )
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    db.delete(comment)
    db.commit()
