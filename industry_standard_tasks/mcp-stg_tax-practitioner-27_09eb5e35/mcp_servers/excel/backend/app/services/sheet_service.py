"""Service layer for Sheet operations."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Cell, CellVersion, ColMetadata, RowMetadata, Sheet
from app.schemas.sheet import ColMetadataUpdate, RowMetadataUpdate, SheetCreate, SheetUpdate


def get_sheet(db: Session, sheet_id: str) -> Sheet | None:
    """Get a sheet by ID."""
    stmt = select(Sheet).where(Sheet.id == sheet_id, Sheet.is_deleted == False)  # noqa: E712
    return db.execute(stmt).scalar_one_or_none()


def get_sheets_by_workbook(
    db: Session,
    workbook_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Sheet], int]:
    """Get all sheets for a workbook."""
    base_query = select(Sheet).where(
        Sheet.workbook_id == workbook_id,
        Sheet.is_deleted == False,  # noqa: E712
    )

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(Sheet.sheet_index)
    sheets = list(db.execute(stmt).scalars().all())

    return sheets, total


def get_next_sheet_index(db: Session, workbook_id: str) -> int:
    """Get the next available sheet index for a workbook."""
    stmt = select(func.max(Sheet.sheet_index)).where(
        Sheet.workbook_id == workbook_id,
        Sheet.is_deleted == False,  # noqa: E712
    )
    max_index = db.execute(stmt).scalar()
    return (max_index or -1) + 1


def create_sheet(db: Session, sheet_data: SheetCreate) -> Sheet:
    """Create a new sheet."""
    # Determine sheet index
    sheet_index = sheet_data.sheet_index
    if sheet_index is None:
        sheet_index = get_next_sheet_index(db, sheet_data.workbook_id)

    # Check for a soft-deleted sheet with the same name and rename it
    # to avoid the unique constraint violation
    existing: Sheet | None = db.query(Sheet).filter(
        Sheet.workbook_id == sheet_data.workbook_id,
        Sheet.name == sheet_data.name,
        Sheet.is_deleted.is_(True),
    ).first()
    if existing is not None:
        existing.name = f"{existing.name}_deleted_{existing.id[:8]}"
        db.flush()

    sheet = Sheet(
        workbook_id=sheet_data.workbook_id,
        name=sheet_data.name,
        sheet_index=sheet_index,
    )
    db.add(sheet)
    db.commit()
    db.refresh(sheet)
    return sheet


def update_sheet(db: Session, sheet_id: str, sheet_data: SheetUpdate) -> Sheet | None:
    """Update a sheet."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return None

    update_data = sheet_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(sheet, field, value)

    db.commit()
    db.refresh(sheet)
    return sheet


def move_sheet(db: Session, sheet_id: str, new_index: int) -> Sheet | None:
    """Reorder a sheet within its workbook."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return None

    old_index = sheet.sheet_index

    if new_index == old_index:
        return sheet

    # Shift other sheets
    if new_index > old_index:
        # Moving right: shift sheets between old and new left
        stmt = select(Sheet).where(
            Sheet.workbook_id == sheet.workbook_id,
            Sheet.sheet_index > old_index,
            Sheet.sheet_index <= new_index,
            Sheet.is_deleted == False,  # noqa: E712
        )
        sheets_to_shift = list(db.execute(stmt).scalars().all())
        for s in sheets_to_shift:
            s.sheet_index -= 1
    else:
        # Moving left: shift sheets between new and old right
        stmt = select(Sheet).where(
            Sheet.workbook_id == sheet.workbook_id,
            Sheet.sheet_index >= new_index,
            Sheet.sheet_index < old_index,
            Sheet.is_deleted == False,  # noqa: E712
        )
        sheets_to_shift = list(db.execute(stmt).scalars().all())
        for s in sheets_to_shift:
            s.sheet_index += 1

    sheet.sheet_index = new_index
    db.commit()
    db.refresh(sheet)
    return sheet


def delete_sheet(db: Session, sheet_id: str) -> bool:
    """Delete a sheet (soft delete)."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return False

    sheet.is_deleted = True
    db.commit()
    return True


def duplicate_sheet(
    db: Session,
    sheet_id: str,
    new_name: str | None = None,
    target_index: int | None = None,
) -> Sheet | None:
    """Duplicate a sheet within the same workbook."""
    original = get_sheet(db, sheet_id)
    if not original:
        return None

    # Determine insertion index
    if target_index is not None:
        new_index: int = target_index
    else:
        # Default: insert before the original sheet
        new_index = original.sheet_index

    # Shift sheets at or after the insertion index to make room
    stmt = select(Sheet).where(
        Sheet.workbook_id == original.workbook_id,
        Sheet.sheet_index >= new_index,
        Sheet.is_deleted == False,  # noqa: E712
    )
    sheets_to_shift: list[Sheet] = list(
        db.execute(stmt).scalars().all()
    )
    for s in sheets_to_shift:
        s.sheet_index += 1
    db.flush()

    # Resolve the target name, avoiding unique constraint conflicts
    desired_name: str = new_name or f"{original.name} (Copy)"

    # Rename any soft-deleted sheet that occupies the desired name
    deleted_dup: Sheet | None = db.query(Sheet).filter(
        Sheet.workbook_id == original.workbook_id,
        Sheet.name == desired_name,
        Sheet.is_deleted.is_(True),
    ).first()
    if deleted_dup is not None:
        deleted_dup.name = f"{deleted_dup.name}_deleted_{deleted_dup.id[:8]}"
        db.flush()

    # If a live sheet already has this name, append a numeric suffix
    live_dup: Sheet | None = db.query(Sheet).filter(
        Sheet.workbook_id == original.workbook_id,
        Sheet.name == desired_name,
        Sheet.is_deleted.is_(False),
    ).first()
    if live_dup is not None:
        suffix: int = 2
        while True:
            candidate: str = f"{desired_name} ({suffix})"
            exists: Sheet | None = db.query(Sheet).filter(
                Sheet.workbook_id == original.workbook_id,
                Sheet.name == candidate,
                Sheet.is_deleted.is_(False),
            ).first()
            if exists is None:
                desired_name = candidate
                break
            suffix += 1


    new_sheet = Sheet(
        workbook_id=original.workbook_id,
        name=desired_name,
        sheet_index=new_index,
        frozen_rows=original.frozen_rows,
        frozen_cols=original.frozen_cols,
        default_row_height=original.default_row_height,
        default_col_width=original.default_col_width,
        is_hidden=original.is_hidden,
        is_protected=original.is_protected,
        metadata_json=original.metadata_json,
    )
    db.add(new_sheet)
    db.flush()

    # Duplicate cells
    from app.services.cell_service import duplicate_sheet_cells

    duplicate_sheet_cells(db, original.id, new_sheet.id)

    # Duplicate row metadata
    row_meta_stmt = select(RowMetadata).where(RowMetadata.sheet_id == original.id)
    for rm in db.execute(row_meta_stmt).scalars().all():
        new_rm = RowMetadata(
            sheet_id=new_sheet.id,
            row=rm.row,
            height=rm.height,
            is_hidden=rm.is_hidden,
            format_hash=rm.format_hash,
        )
        db.add(new_rm)

    # Duplicate column metadata
    col_meta_stmt = select(ColMetadata).where(ColMetadata.sheet_id == original.id)
    for cm in db.execute(col_meta_stmt).scalars().all():
        new_cm = ColMetadata(
            sheet_id=new_sheet.id,
            col=cm.col,
            width=cm.width,
            is_hidden=cm.is_hidden,
            format_hash=cm.format_hash,
        )
        db.add(new_cm)

    db.commit()
    db.refresh(new_sheet)
    return new_sheet


# Row/Column operations
def insert_rows(db: Session, sheet_id: str, at: int, count: int = 1) -> bool:
    """Insert rows at a position, shifting existing rows down."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return False

    # Shift cells
    stmt = select(Cell).where(Cell.sheet_id == sheet_id, Cell.row >= at)
    cells = list(db.execute(stmt).scalars().all())
    for cell in cells:
        cell.row += count

    # Shift row metadata
    rm_stmt = select(RowMetadata).where(RowMetadata.sheet_id == sheet_id, RowMetadata.row >= at)
    row_metas = list(db.execute(rm_stmt).scalars().all())
    for rm in row_metas:
        rm.row += count

    db.commit()
    return True


def _create_delete_versions(db: Session, cells: list[Cell]) -> None:
    """Create CellVersion 'delete' records before hard-deleting cells."""
    from datetime import datetime, timezone

    now: datetime = datetime.now(timezone.utc).replace(tzinfo=None)
    for cell in cells:
        version = CellVersion(
            cell_id=cell.id,
            sheet_id=cell.sheet_id,
            row=cell.row,
            col=cell.col,
            value=cell.value,
            formula=cell.formula,
            content_hash=cell.content_hash,
            change_type="delete",
            created_at=now,
        )
        db.add(version)
    db.flush()


def delete_rows(db: Session, sheet_id: str, start: int, end: int) -> bool:
    """Delete rows in a range, shifting remaining rows up."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return False

    count = end - start + 1

    # Delete cells in range
    del_stmt = select(Cell).where(
        Cell.sheet_id == sheet_id,
        Cell.row >= start,
        Cell.row <= end,
    )
    cells_to_delete: list[Cell] = list(db.execute(del_stmt).scalars().all())
    _create_delete_versions(db, cells_to_delete)
    for cell in cells_to_delete:
        db.delete(cell)

    # Shift remaining cells up
    shift_stmt = select(Cell).where(Cell.sheet_id == sheet_id, Cell.row > end)
    cells_to_shift: list[Cell] = list(db.execute(shift_stmt).scalars().all())
    for cell in cells_to_shift:
        cell.row -= count

    # Delete row metadata in range
    rm_del_stmt = select(RowMetadata).where(
        RowMetadata.sheet_id == sheet_id,
        RowMetadata.row >= start,
        RowMetadata.row <= end,
    )
    rm_to_delete: list[RowMetadata] = list(db.execute(rm_del_stmt).scalars().all())
    for rm in rm_to_delete:
        db.delete(rm)

    # Shift remaining row metadata
    rm_shift_stmt = select(RowMetadata).where(
        RowMetadata.sheet_id == sheet_id,
        RowMetadata.row > end,
    )
    rm_to_shift: list[RowMetadata] = list(db.execute(rm_shift_stmt).scalars().all())
    for rm in rm_to_shift:
        rm.row -= count

    db.commit()
    return True


def insert_cols(db: Session, sheet_id: str, at: int, count: int = 1) -> bool:
    """Insert columns at a position, shifting existing columns right."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return False

    # Shift cells
    stmt = select(Cell).where(Cell.sheet_id == sheet_id, Cell.col >= at)
    cells = list(db.execute(stmt).scalars().all())
    for cell in cells:
        cell.col += count

    # Shift column metadata
    cm_stmt = select(ColMetadata).where(ColMetadata.sheet_id == sheet_id, ColMetadata.col >= at)
    col_metas = list(db.execute(cm_stmt).scalars().all())
    for cm in col_metas:
        cm.col += count

    db.commit()
    return True


def delete_cols(db: Session, sheet_id: str, start: int, end: int) -> bool:
    """Delete columns in a range, shifting remaining columns left."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return False

    count = end - start + 1

    # Delete cells in range
    del_stmt = select(Cell).where(
        Cell.sheet_id == sheet_id,
        Cell.col >= start,
        Cell.col <= end,
    )
    cells_to_delete: list[Cell] = list(db.execute(del_stmt).scalars().all())
    _create_delete_versions(db, cells_to_delete)
    for cell in cells_to_delete:
        db.delete(cell)

    # Shift remaining cells left
    shift_stmt = select(Cell).where(Cell.sheet_id == sheet_id, Cell.col > end)
    cells_to_shift = list(db.execute(shift_stmt).scalars().all())
    for cell in cells_to_shift:
        cell.col -= count

    # Delete column metadata in range
    cm_del_stmt = select(ColMetadata).where(
        ColMetadata.sheet_id == sheet_id,
        ColMetadata.col >= start,
        ColMetadata.col <= end,
    )
    cm_to_delete = list(db.execute(cm_del_stmt).scalars().all())
    for cm in cm_to_delete:
        db.delete(cm)

    # Shift remaining column metadata
    cm_shift_stmt = select(ColMetadata).where(
        ColMetadata.sheet_id == sheet_id,
        ColMetadata.col > end,
    )
    cm_to_shift = list(db.execute(cm_shift_stmt).scalars().all())
    for cm in cm_to_shift:
        cm.col -= count

    db.commit()
    return True


def update_row_metadata(
    db: Session,
    sheet_id: str,
    row: int,
    data: RowMetadataUpdate,
) -> RowMetadata | None:
    """Update row metadata (height, hidden)."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return None

    stmt = select(RowMetadata).where(
        RowMetadata.sheet_id == sheet_id,
        RowMetadata.row == row,
    )
    rm = db.execute(stmt).scalar_one_or_none()

    if rm:
        # Update existing
        if data.height is not None:
            rm.height = data.height
        if data.is_hidden is not None:
            rm.is_hidden = data.is_hidden
    else:
        # Create new
        rm = RowMetadata(
            sheet_id=sheet_id,
            row=row,
            height=data.height,
            is_hidden=data.is_hidden if data.is_hidden is not None else False,
        )
        db.add(rm)

    db.commit()
    db.refresh(rm)
    return rm


def update_col_metadata(
    db: Session,
    sheet_id: str,
    col: int,
    data: ColMetadataUpdate,
) -> ColMetadata | None:
    """Update column metadata (width, hidden)."""
    sheet = get_sheet(db, sheet_id)
    if not sheet:
        return None

    stmt = select(ColMetadata).where(
        ColMetadata.sheet_id == sheet_id,
        ColMetadata.col == col,
    )
    cm = db.execute(stmt).scalar_one_or_none()

    if cm:
        # Update existing
        if data.width is not None:
            cm.width = data.width
        if data.is_hidden is not None:
            cm.is_hidden = data.is_hidden
    else:
        # Create new
        cm = ColMetadata(
            sheet_id=sheet_id,
            col=col,
            width=data.width,
            is_hidden=data.is_hidden if data.is_hidden is not None else False,
        )
        db.add(cm)

    db.commit()
    db.refresh(cm)
    return cm
