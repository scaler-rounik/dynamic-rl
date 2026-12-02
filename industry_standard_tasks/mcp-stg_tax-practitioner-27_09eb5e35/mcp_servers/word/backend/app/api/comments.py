"""Comment API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.api.deps import get_db
from app.schemas.comment import (
    CommentCreate,
    CommentListResponse,
    CommentResponse,
    CommentShareResponse,
    CommentUpdate,
    CommentWithRepliesResponse,
)
from app.services import comment_service

router = APIRouter(prefix="/comments", tags=["comments"])


@router.get("/document-name/{document_name}")
def list_comments_by_document_name(
    document_name: str,
    owner_id: int | None = Query(None),
    include_resolved: bool = Query(False),
    db: Session = Depends(get_db),
) -> dict:
    """Get all comments for documents with a specific name.

    Since document names are not unique, this returns comments grouped by document.
    Each document in the response includes its ID, title, and associated comments.
    """
    comments_by_doc = comment_service.get_comments_by_document_name(
        db,
        document_name=document_name,
        owner_id=owner_id,
        include_resolved=include_resolved,
    )

    # Get document info for each document ID
    from app.services import document_service

    result = []
    for doc_id, (comments, total) in comments_by_doc.items():
        document = document_service.get_document_by_id(db, doc_id)
        if document:
            result.append({
                "document_id": doc_id,
                "document_title": document.title,
                "owner_id": document.owner_id,
                "comments": [CommentResponse.model_validate(comment) for comment in comments],
                "total_comments": total,
            })

    return {
        "success": True,
        "document_name": document_name,
        "documents": result,
        "total_documents": len(result),
    }


@router.get("/document/{document_id}", response_model=CommentListResponse)
def list_comments_by_document(
    document_id: int,
    include_resolved: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> CommentListResponse:
    """List all comments for a document."""
    comments, total = comment_service.get_comments_by_document(
        db, document_id, include_resolved=include_resolved, skip=skip, limit=limit
    )
    return CommentListResponse(
        comments=[CommentResponse.model_validate(comment) for comment in comments], total=total
    )


@router.get("/block/{block_id}", response_model=CommentListResponse)
def list_comments_by_block(
    block_id: int,
    include_resolved: bool = Query(False),
    db: Session = Depends(get_db),
) -> CommentListResponse:
    """List all comments for a specific block."""
    comments = comment_service.get_comments_by_block(
        db, block_id, include_resolved=include_resolved
    )
    return CommentListResponse(
        comments=[CommentResponse.model_validate(comment) for comment in comments],
        total=len(comments),
    )


@router.get("/user/{user_id}", response_model=CommentListResponse)
def list_comments_by_user(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> CommentListResponse:
    """List all comments created by a user."""
    comments, total = comment_service.get_comments_by_user(db, user_id, skip=skip, limit=limit)
    return CommentListResponse(
        comments=[CommentResponse.model_validate(comment) for comment in comments], total=total
    )


@router.get("/mentions/user/{user_id}", response_model=CommentListResponse)
def list_comments_mentioning_user(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> CommentListResponse:
    """List all comments where a user is mentioned."""
    comments, total = comment_service.get_comments_mentioning_user(
        db, user_id, skip=skip, limit=limit
    )
    return CommentListResponse(
        comments=[CommentResponse.model_validate(comment) for comment in comments], total=total
    )


@router.get("/{comment_id}", response_model=CommentWithRepliesResponse)
def get_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> CommentWithRepliesResponse:
    """Get a comment by ID with its replies."""
    comment = comment_service.get_comment_by_id(db, comment_id, include_replies=True)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    response_dict = CommentResponse.model_validate(comment).model_dump()
    response_dict["replies"] = [
        CommentResponse.model_validate(reply) for reply in (comment.replies or [])
    ]
    return CommentWithRepliesResponse(**response_dict)


@router.post("", response_model=CommentResponse, status_code=201)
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
    comment_data: CommentUpdate,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Update a comment."""
    comment = comment_service.update_comment(db, comment_id, comment_data)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    return CommentResponse.model_validate(comment)


@router.post("/{comment_id}/resolve", response_model=CommentResponse)
def resolve_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Resolve a comment."""
    comment = comment_service.resolve_comment(db, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    return CommentResponse.model_validate(comment)


@router.post("/{comment_id}/unresolve", response_model=CommentResponse)
def unresolve_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Unresolve a comment."""
    comment = comment_service.unresolve_comment(db, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    return CommentResponse.model_validate(comment)


@router.delete("/{comment_id}")
def delete_comment(
    comment_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Delete a comment."""
    success = comment_service.delete_comment(db, comment_id)
    if not success:
        raise HTTPException(status_code=404, detail="Comment not found")
    return {"message": "Comment deleted successfully"}


@router.post("/{comment_id}/share", response_model=CommentShareResponse)
def share_comment(
    comment_id: int,
    permission: str = Query("view", regex="^(view|edit|comment)$"),
    db: Session = Depends(get_db),
) -> CommentShareResponse:
    """
    Generate a shareable link for a specific comment.

    Returns a URL in the format:
    https://.../w/c/{folder_id}/{document_id}?e={token}&nav={encoded_nav_data}
    """
    import base64
    import json

    from app.schemas.document_link import DocumentLinkCreate
    from app.services import document_link_service, document_service
    from app.utils.id_encoder import encode_document_id, encode_folder_id

    # 1. Get the comment to find the document_id
    comment = comment_service.get_comment_by_id(db, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    # 2. Create or get a link for the document
    # For simplicity, we'll create a new link. In production, you might want to reuse existing links.
    # We assume the current user is the creator (or system user if not authenticated context here)
    # Since we don't have current_user here, we'll use the comment's user_id as creator
    link_data = DocumentLinkCreate(
        document_id=comment.document_id, created_by=comment.user_id, permission=permission
    )
    link = document_link_service.create_link(db, link_data)

    # 3. Get document details for folder_id
    document = document_service.get_document_by_id(db, comment.document_id)
    folder_id = document.folder_id if document else None

    # 4. Encode IDs
    encoded_folder = encode_folder_id(folder_id)
    encoded_doc = encode_document_id(comment.document_id)
    short_token = link.link_token[:6]

    # 5. Create nav parameter
    # Format: base64(json({"c": comment_id}))
    nav_data = {"c": comment_id}
    nav_json = json.dumps(nav_data)
    nav_b64 = base64.urlsafe_b64encode(nav_json.encode()).decode()

    # 6. Construct URL from the configured public base URL (config.yaml
    # apps.<app>.app_url), so share links point at wherever this app is served
    # rather than at a hardcoded dev address.
    base_url = settings.app_url.rstrip("/")

    url = f"{base_url}/w/c/{encoded_folder}/{encoded_doc}?e={short_token}&nav={nav_b64}"

    return CommentShareResponse(url=url)
