"""Service layer for Cell operations."""

import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Cell, CellFormat, CellVersion, ColMetadata, RowMetadata
from app.schemas.cell import CellBatchOperation, CellUpdate
from app.utils.cell_utils import calculate_content_hash, calculate_format_hash


def get_cell(db: Session, cell_id: int) -> Cell | None:
    """Get a cell by ID."""
    stmt = select(Cell).where(Cell.id == cell_id)
    return db.execute(stmt).scalar_one_or_none()


def get_cell_by_position(db: Session, sheet_id: str, row: int, col: int) -> Cell | None:
    """Get a cell by sheet and position."""
    stmt = select(Cell).where(
        Cell.sheet_id == sheet_id,
        Cell.row == row,
        Cell.col == col,
    )
    return db.execute(stmt).scalar_one_or_none()


def get_cells_in_viewport(
    db: Session,
    sheet_id: str,
    top: int,
    left: int,
    bottom: int,
    right: int,
) -> list[Cell]:
    """Get cells within a viewport range."""
    stmt = (
        select(Cell)
        .where(
            Cell.sheet_id == sheet_id,
            Cell.row >= top,
            Cell.row <= bottom,
            Cell.col >= left,
            Cell.col <= right,
        )
        .order_by(Cell.row, Cell.col)
    )
    return list(db.execute(stmt).scalars().all())


def get_viewport_data(
    db: Session,
    sheet_id: str,
    top: int,
    left: int,
    bottom: int,
    right: int,
    include_formats: bool = True,
) -> dict:
    """Get complete viewport data including cells, metadata, and formats."""
    # Get cells
    cells = get_cells_in_viewport(db, sheet_id, top, left, bottom, right)

    # Get row metadata
    row_meta_stmt = select(RowMetadata).where(
        RowMetadata.sheet_id == sheet_id,
        RowMetadata.row >= top,
        RowMetadata.row <= bottom,
    )
    row_metadata = {rm.row: rm for rm in db.execute(row_meta_stmt).scalars().all()}

    # Get column metadata
    col_meta_stmt = select(ColMetadata).where(
        ColMetadata.sheet_id == sheet_id,
        ColMetadata.col >= left,
        ColMetadata.col <= right,
    )
    col_metadata = {cm.col: cm for cm in db.execute(col_meta_stmt).scalars().all()}

    # Get total rows/cols (extent of data)
    max_row_stmt = select(func.max(Cell.row)).where(Cell.sheet_id == sheet_id)
    max_col_stmt = select(func.max(Cell.col)).where(Cell.sheet_id == sheet_id)
    total_rows = (db.execute(max_row_stmt).scalar() or 0) + 1
    total_cols = (db.execute(max_col_stmt).scalar() or 0) + 1

    # Get formats if requested
    formats = None
    if include_formats:
        format_hashes = {cell.format_hash for cell in cells if cell.format_hash}
        if format_hashes:
            format_stmt = select(CellFormat).where(CellFormat.format_hash.in_(format_hashes))
            formats = {
                cf.format_hash: json.loads(cf.format_data)
                for cf in db.execute(format_stmt).scalars().all()
            }

    return {
        "sheet_id": sheet_id,
        "cells": cells,
        "row_metadata": row_metadata,
        "col_metadata": col_metadata,
        "total_rows": total_rows,
        "total_cols": total_cols,
        "formats": formats,
    }


def _values_equal(old: str | None, new: str | None) -> bool:
    """Compare two cell values, treating numerically equal strings as equal.

    E.g. "50.0" and "50" are considered equal because they represent the
    same number.  Also treats None and "" as equivalent (both mean "empty").
    """
    # Normalize: treat empty string as None
    norm_old: str | None = old if old else None
    norm_new: str | None = new if new else None
    if norm_old == norm_new:
        return True
    if norm_old is None or norm_new is None:
        return False
    try:
        return float(norm_old) == float(norm_new)
    except (ValueError, OverflowError):
        return False


def _formulas_equal(old: str | None, new: str | None) -> bool:
    """Compare two formulas, treating None and "" as equivalent."""
    return (old or None) == (new or None)


def set_cell(
    db: Session,
    sheet_id: str,
    row: int,
    col: int,
    value: str | None = None,
    formula: str | None = None,
    data_type: str = "string",
    format_data: dict | None = None,
    note: str | None = None,
    hyperlink: str | None = None,
    dv: str | None = None,
    create_version: bool = True,
    user_id: int | None = None,
    batch_id: str | None = None,
) -> Cell | None:
    """Set a cell value (create or update)."""
    # If both value and formula are empty AND no format/dv data, delete the cell
    # (keep cells that have format-only data like merge_info or data validation)
    if not value and not formula and not format_data and not dv:
        delete_cell(db, sheet_id, row, col)
        return None

    # Check if cell exists
    existing: Cell | None = get_cell_by_position(db, sheet_id, row, col)

    # Calculate content hash
    content_hash: str = calculate_content_hash(value, formula)

    # Handle format
    format_hash: str | None = None
    if format_data:
        format_hash = _get_or_create_format(db, format_data)

    if existing:
        # Only create version if value or formula actually changed
        value_changed: bool = (
            not _values_equal(existing.value, value)
            or not _formulas_equal(existing.formula, formula)
        )
        if create_version and value_changed:
            _create_cell_version(
                db, existing, "update", user_id=user_id, new_value=value,
                batch_id=batch_id,
            )

        # Check if anything at all is different before writing
        needs_write: bool = value_changed
        if existing.data_type != data_type:
            needs_write = True
        if existing.content_hash != content_hash:
            needs_write = True
        if format_hash and existing.format_hash != format_hash:
            needs_write = True
        if note is not None and existing.note != note:
            needs_write = True
        if hyperlink is not None and existing.hyperlink != hyperlink:
            needs_write = True
        if dv is not None and existing.dv != dv:
            needs_write = True

        if not needs_write:
            return existing

        # Update existing cell
        existing.value = value
        existing.formula = formula
        existing.data_type = data_type
        existing.content_hash = content_hash
        if format_hash:
            existing.format_hash = format_hash
        if note is not None:
            existing.note = note
        if hyperlink is not None:
            existing.hyperlink = hyperlink
        if dv is not None:
            existing.dv = dv

        db.commit()
        db.refresh(existing)
        return existing
    else:
        # Create new cell
        cell = Cell(
            sheet_id=sheet_id,
            row=row,
            col=col,
            value=value,
            formula=formula,
            data_type=data_type,
            content_hash=content_hash,
            format_hash=format_hash,
            note=note,
            hyperlink=hyperlink,
            dv=dv,
        )
        db.add(cell)
        db.commit()
        db.refresh(cell)

        if create_version:
            _create_cell_version(
                db, cell, "create", user_id=user_id, new_value=value,
                batch_id=batch_id,
            )

        return cell


def update_cell(db: Session, cell_id: int, data: CellUpdate) -> Cell | None:
    """Update a cell by ID."""
    cell = get_cell(db, cell_id)
    if not cell:
        return None

    update_data: dict = data.model_dump(exclude_unset=True)

    # Determine new value/formula (fall back to current if not provided)
    new_val: str | None = update_data.get("value", cell.value)
    new_formula: str | None = update_data.get("formula", cell.formula)
    val_changed: bool = not _values_equal(cell.value, new_val) or not _formulas_equal(cell.formula, new_formula)

    # Only create version if value or formula actually changed
    if val_changed:
        _create_cell_version(db, cell, "update", new_value=new_val)

    # Handle format separately
    if "format_hash" in update_data and update_data["format_hash"]:
        cell.format_hash = update_data.pop("format_hash")

    for field, value in update_data.items():
        setattr(cell, field, value)

    # Recalculate content hash
    cell.content_hash = calculate_content_hash(cell.value, cell.formula)

    db.commit()
    db.refresh(cell)
    return cell


def delete_cell(db: Session, sheet_id: str, row: int, col: int) -> bool:
    """Delete a cell."""
    cell = get_cell_by_position(db, sheet_id, row, col)
    if not cell:
        return False

    _create_cell_version(db, cell, "delete")
    db.delete(cell)
    db.commit()
    return True


def clear_cell_content(db: Session, sheet_id: str, row: int, col: int) -> Cell | None:
    """Clear cell content but keep formatting."""
    cell = get_cell_by_position(db, sheet_id, row, col)
    if not cell:
        return None

    # Only create version if cell has content to clear
    if cell.value is not None or cell.formula is not None:
        _create_cell_version(db, cell, "update", new_value=None)

    cell.value = None
    cell.formula = None
    cell.display_value = None
    cell.content_hash = None

    # If no format either, delete the cell
    if not cell.format_hash and not cell.note and not cell.hyperlink and not cell.dv:
        db.delete(cell)
        db.commit()
        return None

    db.commit()
    db.refresh(cell)
    return cell


def batch_update_cells(
    db: Session,
    sheet_id: str,
    operations: list[CellBatchOperation],
    user_id: int | None = None,
) -> dict:
    """Execute batch cell operations.

    Returns a dict with ``updated`` / ``deleted`` counts that only reflect
    *actual* changes (i.e. a no-op re-save of an identical cell is NOT
    counted).  This prevents spurious WorkbookVersion snapshots.
    """
    updated: int = 0
    deleted: int = 0
    errors: list[dict] = []

    # Generate a batch_id when there are multiple operations (e.g. paste)
    # so the Show Changes panel can group them into a single entry.
    batch_id: str | None = str(uuid.uuid4()) if len(operations) > 1 else None

    for op in operations:
        try:
            if op.op == "set":
                format_data: dict | None = op.format if op.format else None
                # Peek at the existing cell to determine if value/formula
                # will actually change.  ``set_cell`` always returns the
                # cell object (even on no-op), so we can't rely on its
                # return value alone to decide if an update happened.
                existing: Cell | None = get_cell_by_position(
                    db, sheet_id, op.row, op.col,
                )
                result: Cell | None = set_cell(
                    db,
                    sheet_id,
                    op.row,
                    op.col,
                    value=op.value,
                    formula=op.formula,
                    data_type=op.data_type or "string",
                    format_data=format_data,
                    hyperlink=op.hyperlink,
                    dv=op.dv,
                    create_version=True,
                    user_id=user_id,
                    batch_id=batch_id,
                )
                if result is None:
                    # Cell was deleted because value+formula were empty
                    if existing is not None:
                        deleted += 1
                elif existing is None:
                    # Newly created cell
                    updated += 1
                else:
                    # Existing cell — only count if content actually changed
                    if (
                        not _values_equal(existing.value, op.value)
                        or not _formulas_equal(existing.formula, op.formula)
                    ):
                        updated += 1
            elif op.op == "delete":
                if delete_cell(db, sheet_id, op.row, op.col):
                    deleted += 1
            elif op.op == "clear":
                clear_cell_content(db, sheet_id, op.row, op.col)
                updated += 1
        except Exception as e:
            errors.append({"row": op.row, "col": op.col, "error": str(e)})

    return {"updated": updated, "deleted": deleted, "errors": errors}


def clear_range(
    db: Session,
    sheet_id: str,
    start_row: int,
    start_col: int,
    end_row: int,
    end_col: int,
) -> int:
    """Clear all cells in a range."""
    stmt = select(Cell).where(
        Cell.sheet_id == sheet_id,
        Cell.row >= start_row,
        Cell.row <= end_row,
        Cell.col >= start_col,
        Cell.col <= end_col,
    )
    cells: list[Cell] = list(db.execute(stmt).scalars().all())

    count: int = len(cells)
    for cell in cells:
        _create_cell_version(db, cell, "delete")
        db.delete(cell)

    db.commit()
    return count


def duplicate_sheet_cells(db: Session, source_sheet_id: str, target_sheet_id: str) -> int:
    """Duplicate all cells from one sheet to another."""
    stmt = select(Cell).where(Cell.sheet_id == source_sheet_id)
    source_cells = list(db.execute(stmt).scalars().all())

    for cell in source_cells:
        new_cell = Cell(
            sheet_id=target_sheet_id,
            row=cell.row,
            col=cell.col,
            value=cell.value,
            formula=cell.formula,
            display_value=cell.display_value,
            data_type=cell.data_type,
            content_hash=cell.content_hash,
            format_hash=cell.format_hash,
            note=cell.note,
            hyperlink=cell.hyperlink,
        )
        db.add(new_cell)

    db.flush()
    return len(source_cells)


def _get_or_create_format(db: Session, format_data: dict) -> str:
    """Get existing format or create new one."""
    format_hash = calculate_format_hash(format_data)

    stmt = select(CellFormat).where(CellFormat.format_hash == format_hash)
    existing = db.execute(stmt).scalar_one_or_none()

    if existing:
        existing.reference_count += 1
        return format_hash

    new_format = CellFormat(
        format_hash=format_hash,
        format_data=json.dumps(format_data),
    )
    db.add(new_format)
    db.flush()
    return format_hash


def _create_cell_version(
    db: Session,
    cell: Cell,
    change_type: str,
    user_id: int | None = None,
    new_value: str | None = None,
    batch_id: str | None = None,
) -> None:
    """Create a version record for a cell change."""
    # For "create", the cell didn't exist before so old value is None
    old_value: str | None = None if change_type == "create" else cell.value
    version = CellVersion(
        cell_id=cell.id,
        sheet_id=cell.sheet_id,
        row=cell.row,
        col=cell.col,
        value=old_value,
        formula=cell.formula,
        content_hash=cell.content_hash,
        change_type=change_type,
        user_id=user_id,
        new_value=new_value,
        batch_id=batch_id,
    )
    db.add(version)
    db.flush()
