"""Document share API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.document_share import (
    DocumentShareCreate,
    DocumentShareListResponse,
    DocumentShareResponse,
    DocumentShareUpdate,
    DocumentShareWithUserListResponse,
    DocumentShareWithUserResponse,
)
from app.services import document_share_service

router = APIRouter(prefix="/shares", tags=["document-shares"])


@router.get("/document/{document_id}", response_model=DocumentShareWithUserListResponse)
def list_shares_by_document(
    document_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> DocumentShareWithUserListResponse:
    """List all shares for a document with user data."""
    shares, total = document_share_service.get_shares_with_users(
        db, document_id, skip=skip, limit=limit
    )
    return DocumentShareWithUserListResponse(
        shares=[DocumentShareWithUserResponse.model_validate(share) for share in shares], total=total
    )


@router.get("/user/{user_id}", response_model=DocumentShareListResponse)
def list_shares_for_user(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> DocumentShareListResponse:
    """List all documents shared with a user."""
    shares, total = document_share_service.get_shares_for_user(db, user_id, skip=skip, limit=limit)
    return DocumentShareListResponse(
        shares=[DocumentShareResponse.model_validate(share) for share in shares], total=total
    )


@router.get("/{share_id}", response_model=DocumentShareResponse)
def get_share(
    share_id: int,
    db: Session = Depends(get_db),
) -> DocumentShareResponse:
    """Get a document share by ID."""
    share = document_share_service.get_share_by_id(db, share_id)
    if not share:
        raise HTTPException(status_code=404, detail="Document share not found")
    return DocumentShareResponse.model_validate(share)


@router.post("", response_model=DocumentShareResponse, status_code=201)
def create_share(
    share_data: DocumentShareCreate,
    db: Session = Depends(get_db),
) -> DocumentShareResponse:
    """Create a new document share."""
    share = document_share_service.create_share(db, share_data)
    return DocumentShareResponse.model_validate(share)


@router.patch("/{share_id}", response_model=DocumentShareResponse)
def update_share(
    share_id: int,
    share_data: DocumentShareUpdate,
    db: Session = Depends(get_db),
) -> DocumentShareResponse:
    """Update a document share."""
    share = document_share_service.update_share(db, share_id, share_data)
    if not share:
        raise HTTPException(status_code=404, detail="Document share not found")
    return DocumentShareResponse.model_validate(share)


@router.delete("/{share_id}")
def delete_share(
    share_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Delete a document share."""
    success = document_share_service.delete_share(db, share_id)
    if not success:
        raise HTTPException(status_code=404, detail="Document share not found")
    return {"message": "Document share deleted successfully"}


@router.delete("/revoke/{document_id}/{user_id}")
def revoke_user_access(
    document_id: int,
    user_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Revoke a user's access to a document."""
    success = document_share_service.revoke_user_access(db, document_id, user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Document share not found")
    return {"message": "User access revoked successfully"}
