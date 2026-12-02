"""Document link service for managing shareable links."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document_link import DocumentLink
from app.schemas.document_link import DocumentLinkCreate


def generate_link_token() -> str:
    """Generate a secure random token for shareable links."""
    return secrets.token_urlsafe(32)


def get_link_by_id(db: Session, link_id: int) -> Optional[DocumentLink]:
    """Get a document link by ID."""
    stmt = select(DocumentLink).where(DocumentLink.id == link_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_link_by_token(db: Session, token: str) -> Optional[DocumentLink]:
    """Get a document link by token."""
    stmt = select(DocumentLink).where(DocumentLink.link_token == token)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_links_by_document(
    db: Session, document_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[DocumentLink], int]:
    """Get all shareable links for a document."""
    count_stmt = (
        select(func.count())
        .select_from(DocumentLink)
        .where(DocumentLink.document_id == document_id)
    )
    total = db.execute(count_stmt).scalar() or 0

    stmt = (
        select(DocumentLink)
        .where(DocumentLink.document_id == document_id)
        .order_by(DocumentLink.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = db.execute(stmt)
    links = list(result.scalars().all())
    return links, total


def create_link(db: Session, link_data: DocumentLinkCreate) -> DocumentLink:
    """Create a new shareable link for a document."""
    link_dict = link_data.model_dump()

    # Generate unique token
    link_token = generate_link_token()

    # Ensure token is unique (very unlikely to collide, but check anyway)
    while get_link_by_token(db, link_token):
        link_token = generate_link_token()

    link = DocumentLink(**link_dict, link_token=link_token, is_active=True, access_count=0)
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


def deactivate_link(db: Session, link_id: int) -> Optional[DocumentLink]:
    """Deactivate a shareable link."""
    link = get_link_by_id(db, link_id)
    if not link:
        return None

    link.is_active = False
    db.commit()
    db.refresh(link)
    return link


def activate_link(db: Session, link_id: int) -> Optional[DocumentLink]:
    """Reactivate a shareable link."""
    link = get_link_by_id(db, link_id)
    if not link:
        return None

    link.is_active = True
    db.commit()
    db.refresh(link)
    return link


def delete_link(db: Session, link_id: int) -> bool:
    """Delete a shareable link."""
    link = get_link_by_id(db, link_id)
    if not link:
        return False

    db.delete(link)
    db.commit()
    return True


def increment_access_count(db: Session, link_id: int) -> Optional[DocumentLink]:
    """Increment the access count for a link."""
    link = get_link_by_id(db, link_id)
    if not link:
        return None

    link.access_count += 1
    db.commit()
    db.refresh(link)
    return link


def validate_link(db: Session, token: str) -> tuple[bool, Optional[DocumentLink], Optional[str]]:
    """
    Validate a shareable link token.

    Returns:
        (is_valid, link, error_message)
    """
    link = get_link_by_token(db, token)

    if not link:
        return False, None, "Invalid link token"

    if not link.is_active:
        return False, link, "This link has been deactivated"

    if link.expires_at and link.expires_at < datetime.now(timezone.utc):
        return False, link, "This link has expired"

    return True, link, None
