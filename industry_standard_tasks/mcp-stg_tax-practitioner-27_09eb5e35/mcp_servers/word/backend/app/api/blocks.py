"""Block API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.block import BlockCreate, BlockListResponse, BlockResponse, BlockUpdate
from app.services import block_service

router = APIRouter(prefix="/blocks", tags=["blocks"])


@router.get("/document/{document_id}", response_model=BlockListResponse)
def list_blocks_by_document(
    document_id: int,
    include_deleted: bool = Query(False),
    db: Session = Depends(get_db),
) -> BlockListResponse:
    """List all blocks for a document."""
    blocks = block_service.get_blocks_by_document(db, document_id, include_deleted=include_deleted)
    return BlockListResponse(
        blocks=[BlockResponse.model_validate(block) for block in blocks], total=len(blocks)
    )


@router.get("/{block_id}", response_model=BlockResponse)
def get_block(
    block_id: int,
    db: Session = Depends(get_db),
) -> BlockResponse:
    """Get a block by ID."""
    block = block_service.get_block_by_id(db, block_id)
    if not block:
        raise HTTPException(status_code=404, detail="Block not found")
    return BlockResponse.model_validate(block)


@router.get("/{block_id}/content")
def get_block_content(
    block_id: int,
    db: Session = Depends(get_db),
) -> dict[str, str | None]:
    """Get the full content for a block from the content store."""
    block = block_service.get_block_by_id(db, block_id)
    if not block:
        raise HTTPException(status_code=404, detail="Block not found")

    content = None
    if block.content_hash:
        content = block_service.get_block_content(db, block.content_hash)

    return {"content": content or block.content}


@router.get("/{block_id}/versions")
def get_block_versions(
    block_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Get version history for a block."""
    versions = block_service.get_block_versions(db, block_id)
    return {
        "versions": [
            {
                "id": v.id,
                "block_index": v.block_index,
                "block_type": v.block_type,
                "content_hash": v.content_hash,
                "change_type": v.change_type,
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
        "total": len(versions),
    }


@router.post("", response_model=BlockResponse, status_code=201)
def create_block(
    block_data: BlockCreate,
    db: Session = Depends(get_db),
) -> BlockResponse:
    """Create a new block."""
    block = block_service.create_block(db, block_data)
    return BlockResponse.model_validate(block)


@router.patch("/{block_id}", response_model=BlockResponse)
def update_block(
    block_id: int,
    block_data: BlockUpdate,
    db: Session = Depends(get_db),
) -> BlockResponse:
    """Update a block."""
    block = block_service.update_block(db, block_id, block_data)
    if not block:
        raise HTTPException(status_code=404, detail="Block not found")
    return BlockResponse.model_validate(block)


@router.delete("/{block_id}")
def delete_block(
    block_id: int,
    soft_delete: bool = Query(True),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a block (soft or hard delete)."""
    success = block_service.delete_block(db, block_id, soft_delete=soft_delete)
    if not success:
        raise HTTPException(status_code=404, detail="Block not found")
    return {"message": "Block deleted successfully"}
