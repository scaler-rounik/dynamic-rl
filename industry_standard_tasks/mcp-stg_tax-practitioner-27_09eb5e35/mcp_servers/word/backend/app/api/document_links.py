"""Document link API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.document_link import (
    DocumentLinkCreate,
    DocumentLinkListResponse,
    DocumentLinkPublicResponse,
    DocumentLinkResponse,
)
from app.services import document_link_service

router = APIRouter(prefix="/links", tags=["document-links"])


@router.get("/document/{document_id}", response_model=DocumentLinkListResponse)
def list_links_by_document(
    document_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> DocumentLinkListResponse:
    """List all shareable links for a document."""
    links, total = document_link_service.get_links_by_document(
        db, document_id, skip=skip, limit=limit
    )
    return DocumentLinkListResponse(
        links=[DocumentLinkResponse.model_validate(link) for link in links], total=total
    )


@router.get("/{link_id}", response_model=DocumentLinkResponse)
def get_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> DocumentLinkResponse:
    """Get a shareable link by ID."""
    link = document_link_service.get_link_by_id(db, link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")
    return DocumentLinkResponse.model_validate(link)


@router.get("/validate/{token}", response_model=DocumentLinkPublicResponse)
def validate_link(
    token: str,
    db: Session = Depends(get_db),
) -> DocumentLinkPublicResponse:
    """
    Validate a shareable link token and return document access info.

    This endpoint is public and doesn't require authentication.
    Use this to check if a link is valid before accessing the document.
    """
    is_valid, link, error_message = document_link_service.validate_link(db, token)

    if not is_valid:
        return DocumentLinkPublicResponse(
            document_id=link.document_id if link else 0,
            permission="",
            is_valid=False,
            message=error_message,
        )

    # Increment access count
    document_link_service.increment_access_count(db, link.id)  # type: ignore[union-attr]

    return DocumentLinkPublicResponse(
        document_id=link.document_id,  # type: ignore[union-attr]
        permission=link.permission or "view",  # type: ignore[union-attr]
        is_valid=True,
        message="Link is valid",
    )


@router.post("", response_model=DocumentLinkResponse, status_code=201)
def create_link(
    link_data: DocumentLinkCreate,
    db: Session = Depends(get_db),
) -> DocumentLinkResponse:
    """
    Create a new shareable link for a document.

    Example:
    ```json
    {
      "document_id": 1,
      "created_by": 1,
      "permission": "view",
      "expires_at": "2025-12-31T23:59:59"
    }
    ```

    The link_token will be automatically generated.
    """
    from app.services import document_service
    from app.utils.id_encoder import encode_document_id, encode_folder_id

    link = document_link_service.create_link(db, link_data)

    # Get the document to find its folder_id
    document = document_service.get_document_by_id(db, link.document_id)
    folder_id = document.folder_id if document else None

    # Create response with encoded IDs
    response = DocumentLinkResponse.model_validate(link)
    response.encoded_folder_id = encode_folder_id(folder_id)
    response.encoded_document_id = encode_document_id(link.document_id)

    return response


@router.post("/{link_id}/deactivate", response_model=DocumentLinkResponse)
def deactivate_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> DocumentLinkResponse:
    """Deactivate a shareable link (can be reactivated later)."""
    link = document_link_service.deactivate_link(db, link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")
    return DocumentLinkResponse.model_validate(link)


@router.post("/{link_id}/activate", response_model=DocumentLinkResponse)
def activate_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> DocumentLinkResponse:
    """Reactivate a deactivated shareable link."""
    link = document_link_service.activate_link(db, link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")
    return DocumentLinkResponse.model_validate(link)


@router.delete("/{link_id}")
def delete_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a shareable link."""
    success = document_link_service.delete_link(db, link_id)
    if not success:
        raise HTTPException(status_code=404, detail="Link not found")
    return {"message": "Link deleted successfully"}
