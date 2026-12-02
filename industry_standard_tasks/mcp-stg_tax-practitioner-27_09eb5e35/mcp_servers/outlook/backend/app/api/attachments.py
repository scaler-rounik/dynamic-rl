"""Attachments API endpoints."""

from __future__ import annotations

import base64
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.attachment import Attachment

router = APIRouter(prefix="/attachments", tags=["attachments"])

# Maximum file size: 10MB
MAX_FILE_SIZE = 10 * 1024 * 1024

# Allowed MIME types
ALLOWED_MIME_TYPES = {
    # PDF
    "application/pdf",
    # Images
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/bmp",
    # Word documents
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    # Excel spreadsheets
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    # PowerPoint presentations
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    # Text
    "text/plain",
    "text/csv",
}


class UploadedAttachment(BaseModel):
    """Response schema for uploaded attachment."""
    
    temp_id: str
    filename: str
    content_type: str
    size_bytes: int
    file_data: str  # Base64 encoded


class AttachmentInfo(BaseModel):
    """Schema for attachment info when creating message."""
    
    filename: str
    content_type: str
    size_bytes: int
    file_data: str
    is_inline: bool = False
    content_id: str | None = None


@router.post("/upload", response_model=UploadedAttachment)
async def upload_attachment(
    file: UploadFile = File(...),
) -> UploadedAttachment:
    """
    Upload a file attachment.
    
    Returns the file data as base64 encoded string to be included
    when sending the message.
    
    Supported file types:
    - PDF
    - Images (JPEG, PNG, GIF, WebP, BMP)
    - Word documents (DOC, DOCX)
    - Excel spreadsheets (XLS, XLSX)
    - PowerPoint presentations (PPT, PPTX)
    - Text files (TXT, CSV)
    
    Maximum file size: 10MB
    """
    # Read file content
    content = await file.read()
    
    # Check file size
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024 * 1024)}MB",
        )
    
    # Check MIME type
    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File type '{content_type}' is not supported. Supported types: PDF, images, Word, Excel, PowerPoint, text files.",
        )
    
    # Encode to base64
    file_data = base64.b64encode(content).decode("utf-8")
    
    # Generate a temporary ID for frontend tracking
    import uuid
    temp_id = str(uuid.uuid4())
    
    return UploadedAttachment(
        temp_id=temp_id,
        filename=file.filename or "untitled",
        content_type=content_type,
        size_bytes=len(content),
        file_data=file_data,
    )


@router.post("/upload-multiple", response_model=List[UploadedAttachment])
async def upload_multiple_attachments(
    files: List[UploadFile] = File(...),
) -> List[UploadedAttachment]:
    """Upload multiple file attachments at once."""
    results = []
    
    for file in files:
        content = await file.read()
        
        # Check file size
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File '{file.filename}' is too large. Maximum size is {MAX_FILE_SIZE // (1024 * 1024)}MB",
            )
        
        # Check MIME type
        content_type = file.content_type or "application/octet-stream"
        if content_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"File type '{content_type}' for '{file.filename}' is not supported.",
            )
        
        # Encode to base64
        file_data = base64.b64encode(content).decode("utf-8")
        
        import uuid
        temp_id = str(uuid.uuid4())
        
        results.append(UploadedAttachment(
            temp_id=temp_id,
            filename=file.filename or "untitled",
            content_type=content_type,
            size_bytes=len(content),
            file_data=file_data,
        ))
    
    return results


@router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: int,
    db: Session = Depends(get_db),
) -> Response:
    """
    Download an attachment by ID.
    
    Returns the file with appropriate Content-Type and Content-Disposition headers.
    """
    attachment = db.query(Attachment).filter(Attachment.id == attachment_id).first()
    
    if not attachment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attachment not found",
        )
    
    # Decode base64 to bytes
    try:
        file_bytes = base64.b64decode(attachment.file_data)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to decode attachment data",
        )
    
    # Return file response
    return Response(
        content=file_bytes,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{attachment.filename}"',
            "Content-Length": str(len(file_bytes)),
        },
    )


@router.get("/{attachment_id}/preview")
def preview_attachment(
    attachment_id: int,
    db: Session = Depends(get_db),
) -> Response:
    """
    Preview an attachment inline (for images and PDFs).
    
    Returns the file with Content-Disposition: inline for browser preview.
    """
    attachment = db.query(Attachment).filter(Attachment.id == attachment_id).first()
    
    if not attachment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attachment not found",
        )
    
    # Only allow preview for images and PDFs
    previewable_types = {
        "image/jpeg", "image/jpg", "image/png", "image/gif", 
        "image/webp", "image/bmp", "application/pdf",
    }
    
    if attachment.content_type not in previewable_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="This file type cannot be previewed inline",
        )
    
    # Decode base64 to bytes
    try:
        file_bytes = base64.b64decode(attachment.file_data)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to decode attachment data",
        )
    
    # Return file response with inline disposition
    return Response(
        content=file_bytes,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": f'inline; filename="{attachment.filename}"',
            "Content-Length": str(len(file_bytes)),
        },
    )
