"""Note API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.note import (
    NoteCreate,
    NoteListResponse,
    NoteResponse,
    NoteUpdate,
)
from app.services import note_service

router = APIRouter(prefix="/notes", tags=["Notes"])


@router.get(
    "/sheet/{sheet_id}",
    response_model=NoteListResponse,
    summary="List notes for a sheet",
    description="Get all notes for a specific sheet.",
)
def list_notes_by_sheet(
    sheet_id: str,
    skip: int = Query(0, ge=0, description="Number of notes to skip"),
    limit: int = Query(1000, ge=1, le=10000, description="Maximum number of notes"),
    db: Session = Depends(get_db),
) -> NoteListResponse:
    """Get all notes for a sheet."""
    notes, total = note_service.get_notes_by_sheet(db, sheet_id, skip=skip, limit=limit)
    return NoteListResponse(
        notes=[NoteResponse.model_validate(n) for n in notes],
        total=total,
    )


@router.get(
    "/cell",
    response_model=NoteResponse | None,
    summary="Get note at a cell",
    description="Get the note at a specific cell location.",
)
def get_note_at_cell(
    sheet_id: str = Query(..., description="Sheet ID"),
    row: int = Query(..., ge=0, description="0-indexed row number"),
    col: int = Query(..., ge=0, description="0-indexed column number"),
    db: Session = Depends(get_db),
) -> NoteResponse | None:
    """Get the note at a specific cell."""
    note = note_service.get_note_at_cell(db, sheet_id, row, col)
    if not note:
        return None
    return NoteResponse.model_validate(note)


@router.get(
    "/{note_id}",
    response_model=NoteResponse,
    summary="Get a note by ID",
    description="Get a specific note by its ID.",
)
def get_note(
    note_id: int,
    db: Session = Depends(get_db),
) -> NoteResponse:
    """Get a note by ID."""
    note = note_service.get_note(db, note_id)
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note {note_id} not found",
        )
    return NoteResponse.model_validate(note)


@router.post(
    "",
    response_model=NoteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or update a note",
    description="Create a new note at a cell, or update existing note at that cell.",
)
def create_note(
    note_data: NoteCreate,
    db: Session = Depends(get_db),
) -> NoteResponse:
    """Create or update a note at a cell."""
    note = note_service.create_or_update_note(db, note_data)
    return NoteResponse.model_validate(note)


@router.patch(
    "/{note_id}",
    response_model=NoteResponse,
    summary="Update a note",
    description="Update the content of an existing note.",
)
def update_note(
    note_id: int,
    data: NoteUpdate,
    db: Session = Depends(get_db),
) -> NoteResponse:
    """Update a note."""
    note = note_service.update_note(db, note_id, data)
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note {note_id} not found",
        )
    return NoteResponse.model_validate(note)


@router.delete(
    "/{note_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a note",
    description="Delete a note by its ID.",
)
def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a note."""
    success = note_service.delete_note(db, note_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note {note_id} not found",
        )
