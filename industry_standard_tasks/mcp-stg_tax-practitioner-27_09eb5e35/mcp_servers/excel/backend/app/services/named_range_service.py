"""Service layer for NamedRange operations."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NamedRange
from app.schemas.named_range import NamedRangeCreate, NamedRangeUpdate


def get_named_range(db: Session, named_range_id: int) -> NamedRange | None:
    """Get a named range by ID."""
    stmt = select(NamedRange).where(NamedRange.id == named_range_id)
    return db.execute(stmt).scalar_one_or_none()


def get_named_ranges_by_workbook(
    db: Session,
    workbook_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[NamedRange], int]:
    """Get all named ranges for a workbook."""
    base_query = select(NamedRange).where(NamedRange.workbook_id == workbook_id)

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(NamedRange.name)
    named_ranges = list(db.execute(stmt).scalars().all())

    return named_ranges, total


def get_named_range_by_name(
    db: Session,
    workbook_id: str,
    name: str,
    sheet_id: str | None = None,
) -> NamedRange | None:
    """Get a named range by name within a scope."""
    stmt = select(NamedRange).where(
        NamedRange.workbook_id == workbook_id,
        NamedRange.name == name,
    )
    if sheet_id:
        stmt = stmt.where(NamedRange.sheet_id == sheet_id)
    else:
        stmt = stmt.where(NamedRange.sheet_id == None)  # noqa: E711

    return db.execute(stmt).scalar_one_or_none()


def create_named_range(db: Session, data: NamedRangeCreate) -> NamedRange:
    """Create a new named range."""
    named_range = NamedRange(
        workbook_id=data.workbook_id,
        sheet_id=data.sheet_id,
        name=data.name,
        range_ref=data.range_ref,
    )
    db.add(named_range)
    db.commit()
    db.refresh(named_range)
    return named_range


def update_named_range(
    db: Session,
    named_range_id: int,
    data: NamedRangeUpdate,
) -> NamedRange | None:
    """Update a named range."""
    named_range = get_named_range(db, named_range_id)
    if not named_range:
        return None

    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(named_range, field, value)

    db.commit()
    db.refresh(named_range)
    return named_range


def delete_named_range(db: Session, named_range_id: int) -> bool:
    """Delete a named range."""
    named_range = get_named_range(db, named_range_id)
    if not named_range:
        return False

    db.delete(named_range)
    db.commit()
    return True
