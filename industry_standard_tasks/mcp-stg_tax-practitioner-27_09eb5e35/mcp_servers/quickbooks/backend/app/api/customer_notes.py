"""API endpoints for customer notes and comments."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.models.customer_note import CustomerNote, CustomerNoteComment
from app.schemas.customer_note import (
    CustomerNoteCommentCreate,
    CustomerNoteCommentResponse,
    CustomerNoteCreate,
    CustomerNoteListResponse,
    CustomerNoteResponse,
    CustomerNoteUpdate,
)

router = APIRouter(prefix="/customers", tags=["customer-notes"])


@router.get("/{customer_id}/notes", response_model=CustomerNoteListResponse)
def list_customer_notes(
    customer_id: int,
    starred_only: bool = False,
    db: Session = DbSession,
) -> CustomerNoteListResponse:
    """List all notes for a customer, newest first."""
    query = (
        db.query(CustomerNote)
        .options(joinedload(CustomerNote.comments))
        .filter(CustomerNote.customer_id == customer_id)
    )
    if starred_only:
        query = query.filter(CustomerNote.starred.is_(True))
    query = query.order_by(CustomerNote.created_at.desc())
    notes = query.all()
    return CustomerNoteListResponse(
        notes=[CustomerNoteResponse.model_validate(n) for n in notes],
        total=len(notes),
    )


@router.post("/{customer_id}/notes", response_model=CustomerNoteResponse, status_code=201)
def create_customer_note(
    customer_id: int,
    payload: CustomerNoteCreate,
    db: Session = DbSession,
) -> CustomerNoteResponse:
    """Create a new note for a customer."""
    note = CustomerNote(
        customer_id=customer_id,
        title=payload.title,
        body=payload.body,
        author=payload.author,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return CustomerNoteResponse.model_validate(note)


@router.patch("/{customer_id}/notes/{note_id}", response_model=CustomerNoteResponse)
def update_customer_note(
    customer_id: int,
    note_id: int,
    payload: CustomerNoteUpdate,
    db: Session = DbSession,
) -> CustomerNoteResponse:
    """Update a customer note (title, body, or starred)."""
    note = (
        db.query(CustomerNote)
        .options(joinedload(CustomerNote.comments))
        .filter(CustomerNote.customer_id == customer_id, CustomerNote.id == note_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(note, key, value)
    db.commit()
    db.refresh(note)
    return CustomerNoteResponse.model_validate(note)


@router.delete("/{customer_id}/notes/{note_id}", status_code=204)
def delete_customer_note(
    customer_id: int,
    note_id: int,
    db: Session = DbSession,
) -> None:
    """Delete a customer note and its comments."""
    note = (
        db.query(CustomerNote)
        .filter(CustomerNote.customer_id == customer_id, CustomerNote.id == note_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(note)
    db.commit()


@router.post(
    "/{customer_id}/notes/{note_id}/comments",
    response_model=CustomerNoteCommentResponse,
    status_code=201,
)
def create_comment(
    customer_id: int,
    note_id: int,
    payload: CustomerNoteCommentCreate,
    db: Session = DbSession,
) -> CustomerNoteCommentResponse:
    """Add a comment to a customer note."""
    note = (
        db.query(CustomerNote)
        .filter(CustomerNote.customer_id == customer_id, CustomerNote.id == note_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    comment = CustomerNoteComment(
        note_id=note_id,
        author=payload.author,
        text=payload.text,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return CustomerNoteCommentResponse.model_validate(comment)


@router.patch(
    "/{customer_id}/notes/{note_id}/comments/{comment_id}",
    response_model=CustomerNoteCommentResponse,
)
def update_comment(
    customer_id: int,
    note_id: int,
    comment_id: int,
    payload: CustomerNoteCommentCreate,
    db: Session = DbSession,
) -> CustomerNoteCommentResponse:
    """Update a comment's text."""
    comment = (
        db.query(CustomerNoteComment)
        .join(CustomerNote)
        .filter(
            CustomerNote.customer_id == customer_id,
            CustomerNoteComment.note_id == note_id,
            CustomerNoteComment.id == comment_id,
        )
        .first()
    )
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    comment.text = payload.text
    db.commit()
    db.refresh(comment)
    return CustomerNoteCommentResponse.model_validate(comment)


@router.delete(
    "/{customer_id}/notes/{note_id}/comments/{comment_id}",
    status_code=204,
)
def delete_comment(
    customer_id: int,
    note_id: int,
    comment_id: int,
    db: Session = DbSession,
) -> None:
    """Delete a comment."""
    comment = (
        db.query(CustomerNoteComment)
        .join(CustomerNote)
        .filter(
            CustomerNote.customer_id == customer_id,
            CustomerNoteComment.note_id == note_id,
            CustomerNoteComment.id == comment_id,
        )
        .first()
    )
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    db.delete(comment)
    db.commit()
