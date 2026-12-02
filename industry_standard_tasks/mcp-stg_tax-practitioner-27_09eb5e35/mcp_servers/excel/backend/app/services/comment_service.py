"""Service layer for Comment operations."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Comment, CommentMention
from app.schemas.comment import CommentCreate, CommentUpdate
from app.utils.cell_utils import to_cell_ref


def get_comment(db: Session, comment_id: int) -> Comment | None:
    """Get a comment by ID."""
    stmt = select(Comment).options(selectinload(Comment.mentions)).where(Comment.id == comment_id)
    return db.execute(stmt).scalar_one_or_none()


def get_comment_with_replies(db: Session, comment_id: int) -> Comment | None:
    """Get a comment with all replies."""
    stmt = (
        select(Comment)
        .options(
            selectinload(Comment.mentions),
            selectinload(Comment.replies).selectinload(Comment.mentions),
        )
        .where(Comment.id == comment_id)
    )
    return db.execute(stmt).scalar_one_or_none()


def get_comments_by_workbook(
    db: Session,
    workbook_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Comment], int]:
    """Get all comments (root + replies) for a workbook."""
    base_query = select(Comment).where(
        Comment.workbook_id == workbook_id,
    )

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = (
        base_query.options(selectinload(Comment.mentions))
        .offset(skip)
        .limit(limit)
        .order_by(Comment.created_at.desc())
    )
    comments = list(db.execute(stmt).scalars().all())

    return comments, total


def get_comments_by_sheet(
    db: Session,
    sheet_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Comment], int]:
    """Get all comments (root + replies) for a sheet."""
    base_query = select(Comment).where(
        Comment.sheet_id == sheet_id,
    )

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = (
        base_query.options(selectinload(Comment.mentions))
        .offset(skip)
        .limit(limit)
        .order_by(Comment.created_at.desc())
    )
    comments = list(db.execute(stmt).scalars().all())

    return comments, total


def get_comments_at_cell(
    db: Session,
    sheet_id: str,
    row: int,
    col: int,
) -> list[Comment]:
    """Get all comments at a specific cell."""
    stmt = (
        select(Comment)
        .options(selectinload(Comment.mentions))
        .where(
            Comment.sheet_id == sheet_id,
            Comment.row_start == row,
            Comment.col_start == col,
            Comment.parent_comment_id.is_(None),
        )
        .order_by(Comment.created_at.desc())
    )
    return list(db.execute(stmt).scalars().all())


def create_comment(db: Session, comment_data: CommentCreate) -> Comment:
    """Create a new comment."""
    # Generate cell reference
    cell_ref = to_cell_ref(comment_data.row_start, comment_data.col_start)
    if comment_data.row_end is not None and comment_data.col_end is not None:
        end_ref = to_cell_ref(comment_data.row_end, comment_data.col_end)
        cell_ref = f"{cell_ref}:{end_ref}"

    comment = Comment(
        workbook_id=comment_data.workbook_id,
        sheet_id=comment_data.sheet_id,
        user_id=comment_data.user_id,
        row_start=comment_data.row_start,
        col_start=comment_data.col_start,
        row_end=comment_data.row_end,
        col_end=comment_data.col_end,
        cell_ref=comment_data.cell_ref or cell_ref,
        content=comment_data.content,
        parent_comment_id=comment_data.parent_comment_id,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment


def update_comment(db: Session, comment_id: int, data: CommentUpdate) -> Comment | None:
    """Update a comment."""
    comment = get_comment(db, comment_id)
    if not comment:
        return None

    if data.content is not None:
        comment.content = data.content
    if data.row_start is not None:
        comment.row_start = data.row_start
    if data.col_start is not None:
        comment.col_start = data.col_start
    if data.cell_ref is not None:
        comment.cell_ref = data.cell_ref
    elif data.row_start is not None or data.col_start is not None:
        row: int = data.row_start if data.row_start is not None else comment.row_start
        col: int = data.col_start if data.col_start is not None else comment.col_start
        comment.cell_ref = to_cell_ref(row, col)

    db.commit()
    db.refresh(comment)
    return comment


def resolve_comment(db: Session, comment_id: int) -> Comment | None:
    """Mark a comment thread as resolved."""
    comment = get_comment(db, comment_id)
    if not comment:
        return None

    comment.is_resolved = True
    db.commit()
    db.refresh(comment)
    return comment


def unresolve_comment(db: Session, comment_id: int) -> Comment | None:
    """Reopen a resolved comment thread."""
    comment = get_comment(db, comment_id)
    if not comment:
        return None

    comment.is_resolved = False
    db.commit()
    db.refresh(comment)
    return comment


def delete_comment(db: Session, comment_id: int) -> bool:
    """Delete a comment and all its replies."""
    comment: Comment | None = get_comment(db, comment_id)
    if not comment:
        return False

    # Explicitly delete replies first (safety net if FK cascade is not active)
    for reply in list(comment.replies):
        db.delete(reply)

    db.delete(comment)
    db.commit()
    return True


def add_mention(
    db: Session,
    comment_id: int,
    entity_type: str,
    entity_id: int | None = None,
    meta: str | None = None,
) -> CommentMention:
    """Add a mention to a comment."""
    mention = CommentMention(
        comment_id=comment_id,
        entity_type=entity_type,
        entity_id=entity_id,
        meta=meta,
    )
    db.add(mention)
    db.commit()
    db.refresh(mention)
    return mention
