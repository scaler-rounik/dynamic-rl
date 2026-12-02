"""Service layer for Workbook operations."""

from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.models import Sheet, Workbook, WorkbookShare
from app.schemas.workbook import WorkbookCreate, WorkbookUpdate


def get_workbook(db: Session, workbook_id: str) -> Workbook | None:
    """Get a workbook by ID."""
    stmt = select(Workbook).where(
        Workbook.id == workbook_id,
        Workbook.is_deleted == False,  # noqa: E712
    )
    return db.execute(stmt).scalar_one_or_none()


def get_workbook_with_sheets(db: Session, workbook_id: str) -> Workbook | None:
    """Get a workbook with all sheets loaded."""
    stmt = (
        select(Workbook)
        .options(selectinload(Workbook.sheets))
        .where(
            Workbook.id == workbook_id,
            Workbook.is_deleted == False,  # noqa: E712
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def _shared_with(user_id: int):
    """Subquery: ids of the workbooks shared with a user (idx_shares_user)."""
    return select(WorkbookShare.workbook_id).where(WorkbookShare.shared_with_user_id == user_id)


def get_workbooks(
    db: Session,
    owner_id: int | None = None,
    folder_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    include_shared: bool = False,
) -> tuple[list[Workbook], int]:
    """Get list of workbooks with optional filters.

    With ``include_shared`` the owner's list also carries the workbooks other users shared with them
    (the home page "Recent" list); each row knows its owner's name.
    """
    base_query = select(Workbook).where(Workbook.is_deleted == False)  # noqa: E712

    if owner_id is not None and include_shared:
        base_query = base_query.where(
            or_(Workbook.owner_id == owner_id, Workbook.id.in_(_shared_with(owner_id)))
        )
    elif owner_id is not None:
        base_query = base_query.where(Workbook.owner_id == owner_id)
    if folder_id is not None:
        base_query = base_query.where(Workbook.folder_id == folder_id)

    # Count total with COUNT(*) instead of loading every matching row
    total = db.execute(
        select(func.count()).select_from(base_query.subquery())
    ).scalar_one()

    # Get paginated results - order by last_accessed_at (most recently opened first),
    # falling back to updated_at for workbooks that haven't been explicitly opened.
    # The id tie-breaker keeps pages stable when timestamps are equal.
    stmt = (
        base_query.options(selectinload(Workbook.folder), selectinload(Workbook.owner))
        .order_by(
            func.coalesce(Workbook.last_accessed_at, Workbook.updated_at).desc(),
            Workbook.id,
        )
        .offset(skip)
        .limit(limit)
    )
    workbooks = list(db.execute(stmt).scalars().all())

    return workbooks, total


def get_shared_workbooks(
    db: Session,
    user_id: int,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Workbook], int]:
    """Get workbooks shared with a user (most recently opened / modified first, paginated)."""
    base_query = select(Workbook).where(
        Workbook.id.in_(_shared_with(user_id)),
        Workbook.is_deleted == False,  # noqa: E712
    )
    total = db.execute(select(func.count()).select_from(base_query.subquery())).scalar_one()
    stmt = (
        base_query.options(selectinload(Workbook.folder), selectinload(Workbook.owner))
        .order_by(func.coalesce(Workbook.last_accessed_at, Workbook.updated_at).desc(), Workbook.id)
        .offset(skip)
        .limit(limit)
    )
    workbooks = list(db.execute(stmt).scalars().all())

    return workbooks, total


def create_workbook(db: Session, workbook_data: WorkbookCreate) -> Workbook:
    """Create a new workbook with a default sheet."""
    workbook = Workbook(
        title=workbook_data.title,
        owner_id=workbook_data.owner_id,
        folder_id=workbook_data.folder_id,
        metadata_json=workbook_data.metadata_json,
    )
    db.add(workbook)
    db.flush()  # Get the workbook ID

    # Create default sheet
    default_sheet = Sheet(
        workbook_id=workbook.id,
        name="Sheet1",
        sheet_index=0,
    )
    db.add(default_sheet)
    db.flush()

    # Set active sheet
    workbook.active_sheet_id = default_sheet.id

    db.commit()
    db.refresh(workbook)
    return workbook


def update_workbook(
    db: Session,
    workbook_id: str,
    workbook_data: WorkbookUpdate,
) -> Workbook | None:
    """Update a workbook."""
    workbook = get_workbook(db, workbook_id)
    if not workbook:
        return None

    update_data = workbook_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(workbook, field, value)

    db.commit()
    db.refresh(workbook)
    return workbook


def update_last_accessed(db: Session, workbook_id: str) -> Workbook | None:
    """Update the last_accessed_at timestamp."""
    workbook = get_workbook(db, workbook_id)
    if not workbook:
        return None

    # Opening a workbook is not a modification. Workbook.updated_at has an ORM
    # onupdate hook that fires on ANY row UPDATE, so pin it to its current value
    # explicitly; otherwise every open made the workbook look "modified now".
    db.execute(
        update(Workbook)
        .where(Workbook.id == workbook_id)
        .values(
            last_accessed_at=datetime.now(timezone.utc).replace(tzinfo=None),
            updated_at=Workbook.updated_at,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    db.refresh(workbook)
    return workbook


def soft_delete_workbook(
    db: Session,
    workbook_id: str,
    deleted_by: int | None = None,
) -> Workbook | None:
    """Soft delete a workbook."""
    workbook = get_workbook(db, workbook_id)
    if not workbook:
        return None

    workbook.is_deleted = True
    workbook.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    workbook.deleted_by = deleted_by
    db.commit()
    db.refresh(workbook)
    return workbook


def restore_workbook(db: Session, workbook_id: str) -> Workbook | None:
    """Restore a soft-deleted workbook."""
    stmt = select(Workbook).where(
        Workbook.id == workbook_id,
        Workbook.is_deleted == True,  # noqa: E712
    )
    workbook = db.execute(stmt).scalar_one_or_none()
    if not workbook:
        return None

    workbook.is_deleted = False
    workbook.deleted_at = None
    workbook.deleted_by = None
    db.commit()
    db.refresh(workbook)
    return workbook


def hard_delete_workbook(db: Session, workbook_id: str) -> bool:
    """Permanently delete a workbook."""
    stmt = select(Workbook).where(Workbook.id == workbook_id)
    workbook = db.execute(stmt).scalar_one_or_none()
    if not workbook:
        return False

    db.delete(workbook)
    db.commit()
    return True


def duplicate_workbook(
    db: Session,
    workbook_id: str,
    new_owner_id: int | None = None,
    new_title: str | None = None,
) -> Workbook | None:
    """Duplicate a workbook with all sheets and cells."""
    original = get_workbook_with_sheets(db, workbook_id)
    if not original:
        return None

    # Create new workbook
    new_workbook = Workbook(
        title=new_title or f"{original.title} - Copy",
        owner_id=new_owner_id or original.owner_id,
        folder_id=original.folder_id,
        metadata_json=original.metadata_json,
    )
    db.add(new_workbook)
    db.flush()

    # Map old sheet IDs to new sheet IDs
    sheet_id_map: dict[str, str] = {}

    # Duplicate sheets
    for original_sheet in original.sheets:
        if original_sheet.is_deleted:
            continue

        new_sheet = Sheet(
            workbook_id=new_workbook.id,
            name=original_sheet.name,
            sheet_index=original_sheet.sheet_index,
            frozen_rows=original_sheet.frozen_rows,
            frozen_cols=original_sheet.frozen_cols,
            default_row_height=original_sheet.default_row_height,
            default_col_width=original_sheet.default_col_width,
            is_hidden=original_sheet.is_hidden,
            is_protected=original_sheet.is_protected,
            metadata_json=original_sheet.metadata_json,
        )
        db.add(new_sheet)
        db.flush()
        sheet_id_map[original_sheet.id] = new_sheet.id

        # Duplicate cells for this sheet
        from app.services.cell_service import duplicate_sheet_cells

        duplicate_sheet_cells(db, original_sheet.id, new_sheet.id)

    # Set active sheet
    if original.active_sheet_id and original.active_sheet_id in sheet_id_map:
        new_workbook.active_sheet_id = sheet_id_map[original.active_sheet_id]
    elif sheet_id_map:
        new_workbook.active_sheet_id = list(sheet_id_map.values())[0]

    db.commit()
    db.refresh(new_workbook)
    return new_workbook
