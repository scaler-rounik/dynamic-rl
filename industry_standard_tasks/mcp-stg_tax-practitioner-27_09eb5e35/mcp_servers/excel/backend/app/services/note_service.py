"""Service layer for Note operations."""

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.note import Note
from app.models.sheet import Sheet
from app.schemas.note import NoteCreate, NoteUpdate
from app.utils.cell_utils import to_cell_ref


def get_note(db: Session, note_id: int) -> Note | None:
    """Get a note by ID."""
    stmt = select(Note).where(Note.id == note_id)
    return db.execute(stmt).scalar_one_or_none()


def get_notes_by_sheet(
    db: Session,
    sheet_id: str,
    skip: int = 0,
    limit: int = 1000,
) -> tuple[list[Note], int]:
    """Get all notes for a sheet."""
    base_filter = Note.sheet_id == sheet_id

    total: int = db.execute(
        select(func.count()).select_from(Note).where(base_filter)
    ).scalar_one()

    base_query = select(Note).where(base_filter)

    stmt = (
        base_query
        .offset(skip)
        .limit(limit)
        .order_by(Note.created_at.desc())
    )
    notes: list[Note] = list(db.execute(stmt).scalars().all())

    return notes, total


def get_note_at_cell(
    db: Session,
    sheet_id: str,
    row: int,
    col: int,
) -> Note | None:
    """Get the note at a specific cell."""
    stmt = select(Note).where(
        Note.sheet_id == sheet_id,
        Note.row == row,
        Note.col == col,
    )
    return db.execute(stmt).scalar_one_or_none()


def create_or_update_note(db: Session, note_data: NoteCreate) -> Note:
    """Create a new note or update existing one at the same cell."""
    cell_ref: str = to_cell_ref(note_data.row, note_data.col)

    # Derive workbook_id from the sheet to prevent mismatched pairs
    sheet: Sheet | None = db.execute(
        select(Sheet).where(Sheet.id == note_data.sheet_id)
    ).scalar_one_or_none()
    if sheet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {note_data.sheet_id} not found",
        )
    if sheet.workbook_id != note_data.workbook_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="workbook_id does not match the sheet's workbook",
        )

    # Check if a note already exists at this cell
    existing: Note | None = get_note_at_cell(db, note_data.sheet_id, note_data.row, note_data.col)

    if existing is not None:
        existing.content = note_data.content
        existing.cell_ref = cell_ref
        db.commit()
        db.refresh(existing)
        return existing

    note = Note(
        workbook_id=note_data.workbook_id,
        sheet_id=note_data.sheet_id,
        user_id=note_data.user_id,
        row=note_data.row,
        col=note_data.col,
        cell_ref=cell_ref,
        content=note_data.content,
    )
    db.add(note)
    try:
        db.commit()
    except IntegrityError:
        # Race condition: another request created the note concurrently
        db.rollback()
        existing = get_note_at_cell(db, note_data.sheet_id, note_data.row, note_data.col)
        if existing is not None:
            existing.content = note_data.content
            existing.cell_ref = cell_ref
            db.commit()
            db.refresh(existing)
            return existing
        raise
    db.refresh(note)
    return note


def update_note(db: Session, note_id: int, data: NoteUpdate) -> Note | None:
    """Update a note's content."""
    note: Note | None = get_note(db, note_id)
    if not note:
        return None

    if data.content is not None:
        note.content = data.content

    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, note_id: int) -> bool:
    """Delete a note."""
    note: Note | None = get_note(db, note_id)
    if not note:
        return False

    db.delete(note)
    db.commit()
    return True
