"""Block service for managing block operations."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.block import Block
from app.models.block_content_store import BlockContentStore
from app.models.block_version import BlockVersion
from app.schemas.block import BlockCreate, BlockUpdate


def _calculate_content_hash(content: str) -> str:
    """Calculate SHA-256 hash of content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _normalize_json(value: Any) -> Any:
    """Drop null / empty-object members recursively (they carry no meaning)."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            item = _normalize_json(item)
            if item is None or item == {}:
                continue
            result[key] = item
        return result
    if isinstance(value, list):
        return [_normalize_json(item) for item in value]
    return value


def _same_content(old: Optional[str], new: Optional[str]) -> bool:
    """Whether two block contents are equivalent.

    Content is JSON text; key order, whitespace and null attributes differ
    between writers (seed data, MCP, the editor), so compare parsed values.
    """
    if old == new:
        return True
    if old is None or new is None:
        return False
    try:
        return _normalize_json(json.loads(old)) == _normalize_json(json.loads(new))
    except ValueError:
        return False


def _store_content_in_store(db: Session, content: str, content_type: str = "text") -> str:
    """Store content in the content store and return its hash."""
    content_hash = _calculate_content_hash(content)

    # Check if content already exists
    stmt = select(BlockContentStore).where(BlockContentStore.content_hash == content_hash)
    result = db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        # Increment reference count
        existing.reference_count += 1
        db.commit()
    else:
        # Create new content store entry
        content_store = BlockContentStore(
            content_hash=content_hash, content=content, content_type=content_type, reference_count=1
        )
        db.add(content_store)
        db.commit()

    return content_hash


def _decrement_content_reference(db: Session, content_hash: str) -> None:
    """Decrement reference count for content in store."""
    if not content_hash:
        return

    stmt = select(BlockContentStore).where(BlockContentStore.content_hash == content_hash)
    result = db.execute(stmt)
    content_store = result.scalar_one_or_none()

    if content_store:
        content_store.reference_count -= 1
        if content_store.reference_count <= 0:
            db.delete(content_store)
        db.commit()


def get_block_by_id(db: Session, block_id: int) -> Optional[Block]:
    """Get a block by ID."""
    stmt = select(Block).where(Block.id == block_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_blocks_by_document(
    db: Session, document_id: int, include_deleted: bool = False
) -> list[Block]:
    """Get all blocks for a document."""
    stmt = select(Block).where(Block.document_id == document_id)

    if not include_deleted:
        stmt = stmt.where(Block.is_deleted.is_(False))

    stmt = stmt.order_by(Block.block_index)
    result = db.execute(stmt)
    return list(result.scalars().all())


def create_block(db: Session, block_data: BlockCreate) -> Block:
    """Create a new block."""
    block_dict = block_data.model_dump()

    # Handle content storage
    content = block_dict.get("content")
    if content:
        content_hash = _store_content_in_store(db, content)
        block_dict["content_hash"] = content_hash

    block = Block(**block_dict)
    db.add(block)
    db.commit()
    db.refresh(block)

    # Create version history entry
    version = BlockVersion(
        block_id=block.id,
        block_index=block.block_index,
        block_type=block.block_type,
        content_hash=block.content_hash,
        change_type="create",
    )
    db.add(version)
    db.commit()

    return block


def update_block(db: Session, block_id: int, block_data: BlockUpdate) -> Optional[Block]:
    """Update a block."""
    block = get_block_by_id(db, block_id)
    if not block:
        return None

    update_dict = block_data.model_dump(exclude_unset=True)
    old_content_hash = block.content_hash

    # Drop fields that would not change (content compared as parsed JSON). A
    # no-op update leaves the row and its updated_at alone and records no version.
    update_dict = {
        field: value
        for field, value in update_dict.items()
        if not (
            _same_content(block.content, value)
            if field == "content"
            else getattr(block, field, None) == value
        )
    }
    if not update_dict:
        return block

    # Handle content update
    if "content" in update_dict:
        content = update_dict["content"]
        if content:
            new_content_hash = _store_content_in_store(db, content)
            update_dict["content_hash"] = new_content_hash

            # Decrement old content reference
            if old_content_hash and old_content_hash != new_content_hash:
                _decrement_content_reference(db, old_content_hash)

    for field, value in update_dict.items():
        setattr(block, field, value)

    db.commit()
    db.refresh(block)

    # Create version history entry
    version = BlockVersion(
        block_id=block.id,
        block_index=block.block_index,
        block_type=block.block_type,
        content_hash=block.content_hash,
        change_type="update",
    )
    db.add(version)
    db.commit()

    return block


def delete_block(db: Session, block_id: int, soft_delete: bool = True) -> bool:
    """Delete a block (soft or hard)."""
    block = get_block_by_id(db, block_id)
    if not block:
        return False

    if soft_delete:
        block.is_deleted = True

        # Create version history entry
        version = BlockVersion(
            block_id=block.id,
            block_index=block.block_index,
            block_type=block.block_type,
            content_hash=block.content_hash,
            change_type="delete",
        )
        db.add(version)
        db.commit()
    else:
        # Decrement content reference
        if block.content_hash:
            _decrement_content_reference(db, block.content_hash)

        db.delete(block)
        db.commit()

    return True


def get_block_content(db: Session, content_hash: str) -> Optional[str]:
    """Get block content from content store."""
    stmt = select(BlockContentStore).where(BlockContentStore.content_hash == content_hash)
    result = db.execute(stmt)
    content_store = result.scalar_one_or_none()
    return content_store.content if content_store else None


def get_block_versions(db: Session, block_id: int) -> list[BlockVersion]:
    """Get version history for a block."""
    stmt = (
        select(BlockVersion)
        .where(BlockVersion.block_id == block_id)
        .order_by(BlockVersion.created_at.desc())
    )
    result = db.execute(stmt)
    return list(result.scalars().all())
