"""Document version service for managing document version operations."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document_version import DocumentVersion
from app.schemas.document_version import DocumentVersionCreate


def get_version_by_id(db: Session, version_id: int) -> Optional[DocumentVersion]:
    """Get a document version by ID."""
    stmt = select(DocumentVersion).where(DocumentVersion.id == version_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_versions_by_document(
    db: Session, document_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[DocumentVersion], int]:
    """Get all versions for a document."""
    count_stmt = (
        select(func.count())
        .select_from(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
    )
    total = db.execute(count_stmt).scalar() or 0

    stmt = (
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = db.execute(stmt)
    versions = list(result.scalars().all())
    return versions, total


def get_latest_version(db: Session, document_id: int) -> Optional[DocumentVersion]:
    """Get the latest version for a document."""
    stmt = (
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def create_version(db: Session, version_data: DocumentVersionCreate) -> DocumentVersion:
    """Create a new document version."""
    # Get the latest version number
    latest = get_latest_version(db, version_data.document_id)
    next_version_number = (latest.version_number or 0) + 1 if latest else 1

    version_dict = version_data.model_dump()
    if not version_dict.get("version_number"):
        version_dict["version_number"] = next_version_number

    version = DocumentVersion(**version_dict)
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def delete_version(db: Session, version_id: int) -> bool:
    """Delete a document version."""
    version = get_version_by_id(db, version_id)
    if not version:
        return False

    db.delete(version)
    db.commit()
    return True
