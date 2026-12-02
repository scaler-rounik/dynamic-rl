"""Document API endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.document import (
    DocumentCreate,
    DocumentListResponse,
    DocumentResponse,
    DocumentSettings,
    DocumentSettingsResponse,
    DocumentUpdate,
    DocumentWithBlocksResponse,
)
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=DocumentListResponse)
def list_documents(
    owner_id: int | None = Query(None),
    include_deleted: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user_id: int | None = Query(None, description="Current user ID for admin check"),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List all documents with pagination and optional filtering.

    If current_user_id is provided and the user is an admin (Ankur or Manasvi),
    returns ALL documents regardless of owner_id.
    """
    documents, total = document_service.get_documents(
        db,
        owner_id=owner_id,
        skip=skip,
        limit=limit,
        include_deleted=include_deleted,
        current_user_id=current_user_id
    )
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(doc) for doc in documents], total=total
    )


@router.get("/shared/{user_id}", response_model=DocumentListResponse)
def list_shared_documents(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List documents shared with a user."""
    documents, total = document_service.get_documents_shared_with_user(
        db, user_id=user_id, skip=skip, limit=limit
    )
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(doc) for doc in documents], total=total
    )


@router.get("/by-name/{document_name}")
def get_documents_by_name(
    document_name: str,
    owner_id: int | None = Query(None),
    include_deleted: bool = Query(False),
    include_blocks: bool = Query(False),
    db: Session = Depends(get_db),
) -> dict:
    """Get all documents with a specific name.

    Since document names are not unique, this returns an array of all matching documents.
    When include_blocks=true, each document includes its content blocks.
    """
    documents = document_service.get_documents_by_name(
        db,
        document_name=document_name,
        owner_id=owner_id,
        include_blocks=include_blocks,
        include_deleted=include_deleted,
    )

    if include_blocks:
        serialized = []
        for doc in documents:
            doc_dict = DocumentResponse.model_validate(doc).model_dump()
            doc_dict["blocks"] = [
                {
                    "id": block.id,
                    "block_type": block.block_type,
                    "block_index": block.block_index,
                    "content": block.content,
                    "is_deleted": block.is_deleted,
                }
                for block in doc.blocks
            ]
            serialized.append(doc_dict)
    else:
        serialized = [DocumentResponse.model_validate(doc).model_dump() for doc in documents]

    return {"documents": serialized, "total": len(serialized)}


def _check_access(db: Session, document, current_user_id: int | None) -> None:
    """When the caller names the current user, they must own the document, be an admin,
    or have a document_shares row for it."""
    if current_user_id is None:
        return
    if document_service.get_user_permission(db, document, current_user_id) is None:
        raise HTTPException(status_code=403, detail="You do not have access to this document")


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: int,
    current_user_id: int | None = Query(None, description="Current user ID for the access check"),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Get a document by ID."""
    document = document_service.get_document_by_id(db, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    _check_access(db, document, current_user_id)
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}/permission")
def get_document_permission(
    document_id: int,
    user_id: int = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    """The user's access to a document: owner, edit, view, comment, or null (no access)."""
    document = document_service.get_document_by_id(db, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return {
        "document_id": document_id,
        "user_id": user_id,
        "permission": document_service.get_user_permission(db, document, user_id),
    }


@router.get("/{document_id}/with-blocks", response_model=DocumentWithBlocksResponse)
def get_document_with_blocks(
    document_id: int,
    current_user_id: int | None = Query(None, description="Current user ID for the access check"),
    db: Session = Depends(get_db),
) -> DocumentWithBlocksResponse:
    """Get a document with all its blocks."""
    document = document_service.get_document_by_id(db, document_id, include_blocks=True)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    _check_access(db, document, current_user_id)

    response_dict = DocumentResponse.model_validate(document).model_dump()
    response_dict["blocks"] = [
        {
            "id": block.id,
            "block_type": block.block_type,
            "block_index": block.block_index,
            "content": block.content,
            "is_deleted": block.is_deleted,
        }
        for block in document.blocks
    ]
    return DocumentWithBlocksResponse(**response_dict)


@router.post("", response_model=DocumentResponse, status_code=201)
def create_document(
    document_data: DocumentCreate,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Create a new document."""
    document = document_service.create_document(db, document_data)
    return DocumentResponse.model_validate(document)


@router.patch("/{document_id}", response_model=DocumentResponse)
def update_document(
    document_id: int,
    document_data: DocumentUpdate,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Update a document."""
    document = document_service.update_document(db, document_id, document_data)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.model_validate(document)


@router.post("/{document_id}/access", response_model=DocumentResponse)
def update_last_accessed(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Update the last accessed time for a document."""
    document = document_service.update_last_accessed(db, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.model_validate(document)


@router.post("/{document_id}/delete", response_model=DocumentResponse)
def soft_delete_document(
    document_id: int,
    deleted_by: int = Query(...),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Soft delete a document."""
    document = document_service.soft_delete_document(db, document_id, deleted_by)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.model_validate(document)


@router.post("/{document_id}/restore", response_model=DocumentResponse)
def restore_document(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Restore a soft-deleted document."""
    document = document_service.restore_document(db, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.model_validate(document)


@router.delete("/{document_id}", response_model=DocumentResponse)
def delete_document(
    document_id: int,
    deleted_by: int = Query(...),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Soft delete a document."""
    document = document_service.delete_document(db, document_id, deleted_by)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.model_validate(document)


@router.post("/{document_id}/duplicate", response_model=DocumentResponse, status_code=201)
def duplicate_document(
    document_id: int,
    new_owner_id: int | None = Query(
        None, description="Owner of the new document (defaults to original owner)"
    ),
    new_title: str | None = Query(
        None, description="Title for the new document (defaults to 'Copy of {original}')"
    ),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """
    Create a copy of an existing document with all its blocks.

    This is useful for:
    - Creating templates
    - Duplicating documents for different users
    - Making backups before major edits
    """
    document = document_service.duplicate_document(db, document_id, new_owner_id, new_title)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}/export")
def export_document(
    document_id: int,
    include_blocks: bool = Query(True, description="Include block content"),
    include_comments: bool = Query(False, description="Include comments"),
    include_metadata: bool = Query(True, description="Include document metadata"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Export document as JSON format.

    This endpoint returns the complete document structure including:
    - Document metadata (title, owner, timestamps)
    - All blocks (if include_blocks=true)
    - All comments (if include_comments=true)

    Use this for:
    - Backing up documents
    - Exporting to other formats
    - Document migration
    """
    document = document_service.get_document_by_id(db, document_id, include_blocks=include_blocks)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    export_data = {
        "document": {
            "id": document.id,
            "title": document.title,
            "owner_id": document.owner_id,
            "created_at": document.created_at.isoformat(),
            "updated_at": document.updated_at.isoformat(),
        }
    }

    if include_metadata:
        export_data["document"]["metadata"] = document.metadata_
        export_data["document"]["folder_id"] = document.folder_id

    if include_blocks and document.blocks:
        export_data["blocks"] = [  # type: ignore[assignment]
            {
                "id": block.id,
                "block_type": block.block_type,
                "block_index": block.block_index,
                "page_number": block.page_number,
                "content": block.content,
                "created_at": block.created_at.isoformat(),
                "updated_at": block.updated_at.isoformat(),
            }
            for block in sorted(document.blocks, key=lambda b: b.block_index or 0)
            if not block.is_deleted
        ]

    if include_comments:
        from app.services import comment_service

        comments, _ = comment_service.get_comments_by_document(
            db, document_id, include_resolved=True
        )
        export_data["comments"] = [  # type: ignore[assignment]
            {
                "id": comment.id,
                "user_id": comment.user_id,
                "content": comment.content,
                "block_id": comment.block_id,
                "position_data": comment.position_data,
                "is_resolved": comment.is_resolved,
                "created_at": comment.created_at.isoformat(),
            }
            for comment in comments
        ]

    return export_data


def _effective_settings(values: dict) -> dict:
    """Settings as GET returns them (schema defaults applied, nulls dropped)."""
    return DocumentSettings(**values).model_dump(mode="json", exclude_none=True)


@router.get("/{document_id}/settings", response_model=DocumentSettingsResponse)
def get_document_settings(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentSettingsResponse:
    """
    Get document layout/page settings.

    Returns settings including:
    - Page size (width, height, name)
    - Margins (top, bottom, left, right)
    - Orientation (portrait/landscape)
    - Columns (count, spacing)
    - Page color
    - Page border settings
    """
    document = document_service.get_document_by_id(db, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Parse existing metadata or use defaults
    settings_dict = {}
    if document.metadata_:
        try:
            metadata = json.loads(document.metadata_)
            settings_dict = metadata.get("settings", {})
        except json.JSONDecodeError:
            pass

    return DocumentSettingsResponse(
        document_id=document_id,
        settings=DocumentSettings(**settings_dict),
        updated_at=document.updated_at,
    )


@router.patch("/{document_id}/settings", response_model=DocumentSettingsResponse)
def update_document_settings(
    document_id: int,
    settings: DocumentSettings,
    db: Session = Depends(get_db),
) -> DocumentSettingsResponse:
    """
    Update document layout/page settings.

    Allows partial updates - only provided fields will be updated.

    Settings include:
    - Page size: page_width, page_height, page_size_name
    - Margins: margin_top, margin_bottom, margin_left, margin_right
    - Orientation: 'portrait' or 'landscape'
    - Columns: columns (1, 2, or 3), column_spacing
    - Page color: page_color (hex color)
    - Page border: page_border_style, page_border_weight, page_border_line_style, page_border_color
    """
    document = document_service.get_document_by_id(db, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Parse existing metadata
    metadata = {}
    if document.metadata_:
        try:
            metadata = json.loads(document.metadata_)
        except json.JSONDecodeError:
            metadata = {}

    # Get existing settings
    existing_settings = metadata.get("settings", {})
    previous_settings = dict(existing_settings)

    # Merge with new settings (only update non-None values)
    new_settings_dict = settings.model_dump(exclude_none=True, mode="json")
    existing_settings.update(new_settings_dict)

    # Nothing changed: do not touch the row, so updated_at is not bumped by the
    # editor re-sending the settings it just loaded. Compare the effective
    # settings (schema defaults applied), as GET returns them: re-sending a
    # default for a document without stored settings is not a change either.
    if _effective_settings(existing_settings) == _effective_settings(previous_settings):
        return DocumentSettingsResponse(
            document_id=document_id,
            settings=DocumentSettings(**existing_settings),
            updated_at=document.updated_at,
        )

    # Update metadata
    metadata["settings"] = existing_settings

    # Save to document
    metadata_json = json.dumps(metadata)
    update_data = DocumentUpdate(metadata_=metadata_json)  # type: ignore[call-arg]
    updated_doc = document_service.update_document(db, document_id, update_data)

    if not updated_doc:
        raise HTTPException(status_code=500, detail="Failed to update settings")

    return DocumentSettingsResponse(
        document_id=document_id,
        settings=DocumentSettings(**existing_settings),
        updated_at=updated_doc.updated_at,
    )
