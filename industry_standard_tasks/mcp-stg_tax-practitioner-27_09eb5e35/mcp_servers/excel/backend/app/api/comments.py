"""Comment API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.comment import (
    CommentCreate,
    CommentListResponse,
    CommentResponse,
    CommentUpdate,
    CommentWithRepliesResponse,
)
from app.services import comment_service

router = APIRouter(prefix="/comments", tags=["Comments"])


@router.get("/workbook/{workbook_id}", response_model=CommentListResponse)
def list_comments_by_workbook(
    workbook_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> CommentListResponse:
    """Get all comments for a workbook."""
    comments, total = comment_service.get_comments_by_workbook(
        db,
        workbook_id,
        skip=skip,
        limit=limit,
    )
    return CommentListResponse(
        comments=[CommentResponse.model_validate(c) for c in comments],
        total=total,
    )


@router.get("/sheet/{sheet_id}", response_model=CommentListResponse)
def list_comments_by_sheet(
    sheet_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> CommentListResponse:
    """Get all comments for a sheet."""
    comments, total = comment_service.get_comments_by_sheet(db, sheet_id, skip=skip, limit=limit)
    return CommentListResponse(
        comments=[CommentResponse.model_validate(c) for c in comments],
        total=total,
    )


@router.get("/cell")
def list_comments_at_cell(
    sheet_id: str = Query(...),
    row: int = Query(..., ge=0),
    col: int = Query(..., ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Get all comments at a specific cell."""
    comments = comment_service.get_comments_at_cell(db, sheet_id, row, col)
    return {"comments": [CommentResponse.model_validate(c) for c in comments]}


@router.get("/{comment_id}", response_model=CommentWithRepliesResponse)
def get_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> CommentWithRepliesResponse:
    """Get a comment with replies."""
    comment = comment_service.get_comment_with_replies(db, comment_id)
    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comment {comment_id} not found",
        )
    return CommentWithRepliesResponse(
        id=comment.id,
        workbook_id=comment.workbook_id,
        sheet_id=comment.sheet_id,
        user_id=comment.user_id,
        row_start=comment.row_start,
        col_start=comment.col_start,
        row_end=comment.row_end,
        col_end=comment.col_end,
        cell_ref=comment.cell_ref,
        content=comment.content,
        is_resolved=comment.is_resolved,
        parent_comment_id=comment.parent_comment_id,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
        mentions=[],
        replies=[CommentResponse.model_validate(r) for r in comment.replies],
    )


@router.post("", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
def create_comment(
    comment_data: CommentCreate,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Create a new comment."""
    comment = comment_service.create_comment(db, comment_data)
    return CommentResponse.model_validate(comment)


@router.patch("/{comment_id}", response_model=CommentResponse)
def update_comment(
    comment_id: int,
    data: CommentUpdate,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Update a comment."""
    comment = comment_service.update_comment(db, comment_id, data)
    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comment {comment_id} not found",
        )
    return CommentResponse.model_validate(comment)


@router.post("/{comment_id}/resolve", response_model=CommentResponse)
def resolve_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Mark a comment thread as resolved."""
    comment = comment_service.resolve_comment(db, comment_id)
    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comment {comment_id} not found",
        )
    return CommentResponse.model_validate(comment)


@router.post("/{comment_id}/unresolve", response_model=CommentResponse)
def unresolve_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Reopen a resolved comment thread."""
    comment = comment_service.unresolve_comment(db, comment_id)
    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comment {comment_id} not found",
        )
    return CommentResponse.model_validate(comment)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a comment."""
    success = comment_service.delete_comment(db, comment_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comment {comment_id} not found",
        )
