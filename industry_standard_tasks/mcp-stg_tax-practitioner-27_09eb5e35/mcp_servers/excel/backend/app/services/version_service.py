"""Service layer for Version operations."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Cell, CellVersion, Sheet, WorkbookVersion
from app.schemas.version import WorkbookVersionCreate
from app.utils.cell_utils import calculate_content_hash


def _infer_data_type(value: str | None, formula: str | None) -> str:
    """Infer the cell data_type from its value and formula."""
    if formula:
        return "formula"
    if value is None:
        return "string"
    if value in ("TRUE", "FALSE"):
        return "boolean"
    try:
        float(value)
        return "number"
    except (ValueError, TypeError):
        return "string"


def _restore_cell_fields(
    cell: Cell,
    value: str | None,
    formula: str | None,
    content_hash: str,
) -> None:
    """Update all relevant fields on an existing cell during restore."""
    cell.value = value
    cell.formula = formula
    cell.content_hash = content_hash
    cell.data_type = _infer_data_type(value, formula)
    # display_value may be stale; reset to value so it doesn't show
    # a rendered result from a different formula/value.
    cell.display_value = value


def _create_restored_cell(
    sheet_id: str,
    row: int,
    col: int,
    value: str | None,
    formula: str | None,
    content_hash: str,
) -> Cell:
    """Create a new Cell populated with all fields we can infer."""
    return Cell(
        sheet_id=sheet_id,
        row=row,
        col=col,
        value=value,
        formula=formula,
        display_value=value,
        data_type=_infer_data_type(value, formula),
        content_hash=content_hash,
    )


# WorkbookVersion operations
def get_workbook_version(db: Session, version_id: int) -> WorkbookVersion | None:
    """Get a workbook version by ID."""
    stmt = select(WorkbookVersion).where(WorkbookVersion.id == version_id)
    return db.execute(stmt).scalar_one_or_none()


def get_workbook_versions(
    db: Session,
    workbook_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[WorkbookVersion], int]:
    """Get all versions for a workbook."""
    base_query = select(WorkbookVersion).where(WorkbookVersion.workbook_id == workbook_id)

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(WorkbookVersion.created_at.desc())
    versions = list(db.execute(stmt).scalars().all())

    return versions, total


def get_latest_version(db: Session, workbook_id: str) -> WorkbookVersion | None:
    """Get the latest version for a workbook."""
    stmt = (
        select(WorkbookVersion)
        .where(WorkbookVersion.workbook_id == workbook_id)
        .order_by(WorkbookVersion.created_at.desc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def get_next_version_number(db: Session, workbook_id: str) -> int:
    """Get the next version number for a workbook."""
    stmt = select(func.max(WorkbookVersion.version_number)).where(
        WorkbookVersion.workbook_id == workbook_id
    )
    max_version = db.execute(stmt).scalar()
    return (max_version or 0) + 1


def create_workbook_version(db: Session, data: WorkbookVersionCreate) -> WorkbookVersion:
    """Create a new workbook version."""
    version_number = get_next_version_number(db, data.workbook_id)

    version = WorkbookVersion(
        workbook_id=data.workbook_id,
        version_number=version_number,
        created_by=data.created_by,
        description=data.description,
        is_auto_save=data.is_auto_save,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def delete_workbook_version(db: Session, version_id: int) -> bool:
    """Delete a workbook version."""
    version = get_workbook_version(db, version_id)
    if not version:
        return False

    db.delete(version)
    db.commit()
    return True


# CellVersion operations
def get_cell_versions(
    db: Session,
    cell_id: int,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[CellVersion], int]:
    """Get all versions for a cell."""
    base_query = select(CellVersion).where(CellVersion.cell_id == cell_id)

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(CellVersion.created_at.desc())
    versions = list(db.execute(stmt).scalars().all())

    return versions, total


def get_cell_versions_by_location(
    db: Session,
    sheet_id: str,
    row: int,
    col: int,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[CellVersion], int]:
    """Get all versions for a cell by location."""
    base_query = select(CellVersion).where(
        CellVersion.sheet_id == sheet_id,
        CellVersion.row == row,
        CellVersion.col == col,
    )

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(CellVersion.created_at.desc())
    versions = list(db.execute(stmt).scalars().all())

    return versions, total


def reconstruct_version_cells(
    db: Session,
    workbook_id: str,
    restore_point: datetime,
) -> None:
    """Reconstruct cell state at a given point in time (in-memory only).

    Applies the reverse of all changes after *restore_point* so the
    current DB session reflects the workbook as it was at that moment.
    **Must** be used inside a savepoint / nested transaction that is
    rolled back afterwards.
    """
    # Include ALL sheets (even soft-deleted) so we capture sheets that
    # were deleted after the restore point but existed at that time.
    all_sheets_stmt = select(Sheet).where(
        Sheet.workbook_id == workbook_id,
    )
    all_sheets: list[Sheet] = list(db.execute(all_sheets_stmt).scalars().all())
    if not all_sheets:
        return

    # Restore sheet-level state: un-delete sheets that existed at the
    # restore point, soft-delete sheets created after it.
    sheet_ids: list[str] = []
    for sheet in all_sheets:
        if sheet.created_at <= restore_point:
            sheet.is_deleted = False
            sheet_ids.append(sheet.id)
        else:
            sheet.is_deleted = True

    if not sheet_ids:
        return

    cv_stmt = (
        select(CellVersion)
        .where(
            CellVersion.sheet_id.in_(sheet_ids),
            CellVersion.created_at > restore_point,
        )
        .order_by(CellVersion.created_at.asc())
    )
    future_changes: list[CellVersion] = list(db.execute(cv_stmt).scalars().all())

    oldest_per_cell: dict[tuple[str, int, int], CellVersion] = {}
    for cv in future_changes:
        key = (cv.sheet_id, cv.row, cv.col)
        if key not in oldest_per_cell:
            oldest_per_cell[key] = cv

    for (sid, row, col), cv in oldest_per_cell.items():
        existing: Cell | None = db.execute(
            select(Cell).where(
                Cell.sheet_id == sid, Cell.row == row, Cell.col == col,
            )
        ).scalar_one_or_none()

        if cv.change_type == "create":
            if existing:
                db.delete(existing)
        elif cv.change_type == "delete":
            # Cell was deleted after this point — restore pre-delete snapshot.
            # Always overwrite: a later change may have recreated the cell.
            if cv.value or cv.formula:
                ch: str = calculate_content_hash(cv.value, cv.formula)
                if existing:
                    _restore_cell_fields(existing, cv.value, cv.formula, ch)
                else:
                    db.add(_create_restored_cell(
                        sid, row, col, cv.value, cv.formula, ch,
                    ))
        else:
            if existing:
                ch = calculate_content_hash(cv.value, cv.formula)
                _restore_cell_fields(existing, cv.value, cv.formula, ch)
            elif cv.value or cv.formula:
                ch = calculate_content_hash(cv.value, cv.formula)
                db.add(_create_restored_cell(
                    sid, row, col, cv.value, cv.formula, ch,
                ))

    db.flush()


def restore_workbook_version(
    db: Session,
    version_id: int,
    user_id: int | None = None,
) -> WorkbookVersion | None:
    """Restore a workbook to the state at a given version's timestamp.

    Reverses all cell changes that occurred after the version's created_at,
    then creates a new version snapshot.
    """
    version: WorkbookVersion | None = get_workbook_version(db, version_id)
    if not version:
        return None

    workbook_id: str = version.workbook_id
    restore_point = version.created_at

    # Include ALL sheets (even soft-deleted) so we capture sheets that
    # were deleted after the restore point but existed at that time.
    all_sheets_stmt = select(Sheet).where(
        Sheet.workbook_id == workbook_id,
    )
    all_sheets: list[Sheet] = list(db.execute(all_sheets_stmt).scalars().all())
    if not all_sheets:
        return None

    # Restore sheet-level state: un-delete sheets that existed at the
    # restore point, soft-delete sheets created after it.
    sheet_ids: list[str] = []
    for sheet in all_sheets:
        if sheet.created_at <= restore_point:
            sheet.is_deleted = False
            sheet_ids.append(sheet.id)
        else:
            sheet.is_deleted = True

    if not sheet_ids:
        return None

    # Get all cell versions created AFTER the restore point, ordered ASC
    cv_stmt = (
        select(CellVersion)
        .where(
            CellVersion.sheet_id.in_(sheet_ids),
            CellVersion.created_at > restore_point,
        )
        .order_by(CellVersion.created_at.asc())
    )
    future_changes: list[CellVersion] = list(db.execute(cv_stmt).scalars().all())

    # Group by (sheet_id, row, col) — keep only the OLDEST change per cell
    oldest_per_cell: dict[tuple[str, int, int], CellVersion] = {}
    for cv in future_changes:
        key = (cv.sheet_id, cv.row, cv.col)
        if key not in oldest_per_cell:
            oldest_per_cell[key] = cv

    # Reverse each change to restore cell state at the version point
    for (sid, row, col), cv in oldest_per_cell.items():
        existing: Cell | None = db.execute(
            select(Cell).where(
                Cell.sheet_id == sid, Cell.row == row, Cell.col == col,
            )
        ).scalar_one_or_none()

        if cv.change_type == "create":
            # Cell was created after version → did not exist at version time
            if existing:
                db.delete(existing)
        elif cv.change_type == "delete":
            # Cell was deleted after version → restore pre-delete snapshot.
            # Always overwrite: a later change may have recreated the cell.
            if cv.value or cv.formula:
                ch: str = calculate_content_hash(cv.value, cv.formula)
                if existing:
                    _restore_cell_fields(existing, cv.value, cv.formula, ch)
                else:
                    db.add(_create_restored_cell(
                        sid, row, col, cv.value, cv.formula, ch,
                    ))
        else:
            # Update: cell had a different value at version time
            if existing:
                ch = calculate_content_hash(cv.value, cv.formula)
                _restore_cell_fields(existing, cv.value, cv.formula, ch)
            elif cv.value or cv.formula:
                ch = calculate_content_hash(cv.value, cv.formula)
                db.add(_create_restored_cell(
                    sid, row, col, cv.value, cv.formula, ch,
                ))

    db.flush()

    # Create a new version snapshot for the restore action
    new_version_number: int = get_next_version_number(db, workbook_id)
    new_version = WorkbookVersion(
        workbook_id=workbook_id,
        version_number=new_version_number,
        created_by=user_id,
        description=f"Restored to version {version.version_number or version_id}",
        is_auto_save=False,
    )
    db.add(new_version)
    db.commit()
    db.refresh(new_version)
    return new_version
