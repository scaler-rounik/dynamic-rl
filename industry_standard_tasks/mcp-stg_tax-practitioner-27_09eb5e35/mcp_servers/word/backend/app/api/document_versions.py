"""Document version API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.document_version import (
    DocumentVersionCreate,
    DocumentVersionListResponse,
    DocumentVersionResponse,
)
from app.services import document_version_service

router = APIRouter(prefix="/versions", tags=["document-versions"])


@router.get("/document/{document_id}", response_model=DocumentVersionListResponse)
def list_versions_by_document(
    document_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> DocumentVersionListResponse:
    """List all versions for a document."""
    versions, total = document_version_service.get_versions_by_document(
        db, document_id, skip=skip, limit=limit
    )
    return DocumentVersionListResponse(
        versions=[DocumentVersionResponse.model_validate(version) for version in versions],
        total=total,
    )


@router.get("/document/{document_id}/latest", response_model=DocumentVersionResponse)
def get_latest_version(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentVersionResponse:
    """Get the latest version for a document."""
    version = document_version_service.get_latest_version(db, document_id)
    if not version:
        raise HTTPException(status_code=404, detail="No versions found for this document")
    return DocumentVersionResponse.model_validate(version)


@router.get("/{version_id}", response_model=DocumentVersionResponse)
def get_version(
    version_id: int,
    db: Session = Depends(get_db),
) -> DocumentVersionResponse:
    """Get a document version by ID."""
    version = document_version_service.get_version_by_id(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Document version not found")
    return DocumentVersionResponse.model_validate(version)


@router.post("", response_model=DocumentVersionResponse, status_code=201)
def create_version(
    version_data: DocumentVersionCreate,
    db: Session = Depends(get_db),
) -> DocumentVersionResponse:
    """Create a new document version."""
    version = document_version_service.create_version(db, version_data)
    return DocumentVersionResponse.model_validate(version)


@router.delete("/{version_id}")
def delete_version(
    version_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Delete a document version."""
    success = document_version_service.delete_version(db, version_id)
    if not success:
        raise HTTPException(status_code=404, detail="Document version not found")
    return {"message": "Document version deleted successfully"}
