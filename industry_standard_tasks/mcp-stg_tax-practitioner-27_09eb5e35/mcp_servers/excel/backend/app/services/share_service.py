"""Service layer for Share and Link operations."""

from datetime import datetime, timezone

import bcrypt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import WorkbookLink, WorkbookShare
from app.schemas.share import (
    WorkbookLinkCreate,
    WorkbookLinkUpdate,
    WorkbookShareCreate,
    WorkbookShareUpdate,
)


def _hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against a bcrypt hash."""
    return bcrypt.checkpw(password.encode(), password_hash.encode())


# WorkbookShare operations
def get_share(db: Session, share_id: int) -> WorkbookShare | None:
    """Get a share by ID."""
    stmt = select(WorkbookShare).where(WorkbookShare.id == share_id)
    return db.execute(stmt).scalar_one_or_none()


def get_shares_by_workbook(
    db: Session,
    workbook_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[WorkbookShare], int]:
    """Get all shares for a workbook."""
    base_query = select(WorkbookShare).where(WorkbookShare.workbook_id == workbook_id)

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(WorkbookShare.shared_at.desc())
    shares = list(db.execute(stmt).scalars().all())

    return shares, total


def get_shares_by_user(
    db: Session,
    user_id: int,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[WorkbookShare], int]:
    """Get all shares for a user."""
    base_query = select(WorkbookShare).where(WorkbookShare.shared_with_user_id == user_id)

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(WorkbookShare.shared_at.desc())
    shares = list(db.execute(stmt).scalars().all())

    return shares, total


def create_share(db: Session, share_data: WorkbookShareCreate) -> WorkbookShare:
    """Create a new share. If a share already exists for this workbook+user, update it."""
    # Check for existing share to avoid UniqueConstraint violation
    existing_stmt = select(WorkbookShare).where(
        WorkbookShare.workbook_id == share_data.workbook_id,
        WorkbookShare.shared_with_user_id == share_data.shared_with_user_id,
    )
    existing: WorkbookShare | None = db.execute(existing_stmt).scalar_one_or_none()
    if existing:
        # Update existing share's permission instead of duplicating
        existing.permission = share_data.permission
        if share_data.shared_by is not None:
            existing.shared_by = share_data.shared_by
        db.commit()
        db.refresh(existing)
        return existing

    share = WorkbookShare(
        workbook_id=share_data.workbook_id,
        shared_with_user_id=share_data.shared_with_user_id,
        permission=share_data.permission,
        shared_by=share_data.shared_by,
    )
    db.add(share)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Race condition: another request created the share, fetch and return it
        result: WorkbookShare | None = db.execute(existing_stmt).scalar_one_or_none()
        if result is not None:
            # Reflect the caller's requested values in the response (in-memory only)
            result.permission = share_data.permission
            result.shared_by = share_data.shared_by
            return result
        raise
    db.refresh(share)
    return share


def update_share(db: Session, share_id: int, data: WorkbookShareUpdate) -> WorkbookShare | None:
    """Update a share's permission."""
    share = get_share(db, share_id)
    if not share:
        return None

    if data.permission is not None:
        share.permission = data.permission

    db.commit()
    db.refresh(share)
    return share


def delete_share(db: Session, share_id: int) -> bool:
    """Delete a share (revoke access)."""
    share = get_share(db, share_id)
    if not share:
        return False

    db.delete(share)
    db.commit()
    return True


# WorkbookLink operations
def get_link(db: Session, link_id: int) -> WorkbookLink | None:
    """Get a link by ID."""
    stmt = select(WorkbookLink).where(WorkbookLink.id == link_id)
    return db.execute(stmt).scalar_one_or_none()


def get_link_by_token(db: Session, token: str) -> WorkbookLink | None:
    """Get a link by token."""
    stmt = select(WorkbookLink).where(WorkbookLink.link_token == token)
    return db.execute(stmt).scalar_one_or_none()


def get_links_by_workbook(
    db: Session,
    workbook_id: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[WorkbookLink], int]:
    """Get all links for a workbook."""
    base_query = select(WorkbookLink).where(WorkbookLink.workbook_id == workbook_id)

    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    stmt = base_query.offset(skip).limit(limit).order_by(WorkbookLink.created_at.desc())
    links = list(db.execute(stmt).scalars().all())

    return links, total


def create_link(db: Session, link_data: WorkbookLinkCreate) -> WorkbookLink:
    """Create a new shareable link."""
    hashed_pw: str | None = None
    if link_data.password:
        hashed_pw = _hash_password(link_data.password)

    link = WorkbookLink(
        workbook_id=link_data.workbook_id,
        permission=link_data.permission,
        expires_at=link_data.expires_at,
        created_by=link_data.created_by,
        password_hash=hashed_pw,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


def update_link(
    db: Session, link_id: int, data: WorkbookLinkUpdate
) -> WorkbookLink | None:
    """Update a link's settings."""
    link: WorkbookLink | None = get_link(db, link_id)
    if not link:
        return None

    if data.permission is not None:
        link.permission = data.permission

    if data.expires_at is not None:
        link.expires_at = data.expires_at

    if data.remove_expiration:
        link.expires_at = None

    if data.password is not None and data.password:
        link.password_hash = _hash_password(data.password)

    if data.remove_password:
        link.password_hash = None

    db.commit()
    db.refresh(link)
    return link


def validate_link_password(db: Session, token: str, password: str) -> bool:
    """Validate a link's password. Also checks link is active and not expired."""
    link: WorkbookLink | None = get_link_by_token(db, token)
    if not link or not link.password_hash:
        return False
    if not link.is_active:
        return False
    now: datetime = datetime.now(timezone.utc).replace(tzinfo=None)
    if link.expires_at and link.expires_at < now:
        return False
    return _verify_password(password, link.password_hash)


def validate_link(db: Session, token: str) -> dict:
    """Validate a link and return access info."""
    link = get_link_by_token(db, token)

    if not link:
        return {
            "valid": False,
            "workbook_id": None,
            "permission": None,
            "expired": False,
            "requires_password": False,
        }

    if not link.is_active:
        return {
            "valid": False,
            "workbook_id": None,
            "permission": None,
            "expired": False,
            "requires_password": False,
        }

    # Check expiration
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if link.expires_at and link.expires_at < now:
        return {
            "valid": False,
            "workbook_id": link.workbook_id,
            "permission": None,
            "expired": True,
            "requires_password": bool(link.password_hash),
        }

    # Increment access count
    link.access_count += 1
    db.commit()

    return {
        "valid": True,
        "workbook_id": link.workbook_id,
        "permission": link.permission,
        "expired": False,
        "requires_password": bool(link.password_hash),
    }


def deactivate_link(db: Session, link_id: int) -> WorkbookLink | None:
    """Deactivate a link."""
    link = get_link(db, link_id)
    if not link:
        return None

    link.is_active = False
    db.commit()
    db.refresh(link)
    return link


def activate_link(db: Session, link_id: int) -> WorkbookLink | None:
    """Re-activate a link."""
    link = get_link(db, link_id)
    if not link:
        return None

    link.is_active = True
    db.commit()
    db.refresh(link)
    return link


def delete_link(db: Session, link_id: int) -> bool:
    """Delete a link."""
    link = get_link(db, link_id)
    if not link:
        return False

    db.delete(link)
    db.commit()
    return True
