"""User service for managing user operations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate
from app.utils.security import hash_password


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """Get a user by ID."""
    stmt = select(User).where(User.id == user_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_user_by_email(db: Session, email: str, include_deleted: bool = True) -> Optional[User]:
    """
    Get a user by email.

    Args:
        db: Database session
        email: User email address
        include_deleted: If False, only return non-deleted users (default: True for backward compatibility)

    Returns:
        User object or None if not found
    """
    stmt = select(User).where(User.email == email)
    if not include_deleted:
        stmt = stmt.where(User.is_deleted.is_(False))
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_users(
    db: Session, skip: int = 0, limit: int = 100, include_deleted: bool = False
) -> tuple[list[User], int]:
    """Get all users with pagination."""
    # Build base statements
    count_stmt = select(func.count()).select_from(User)
    stmt = select(User)

    # Exclude deleted users by default
    if not include_deleted:
        count_stmt = count_stmt.where(User.is_deleted.is_(False))
        stmt = stmt.where(User.is_deleted.is_(False))

    # Get total count
    total = db.execute(count_stmt).scalar() or 0

    # Get users with pagination
    stmt = stmt.offset(skip).limit(limit)
    result = db.execute(stmt)
    users = list(result.scalars().all())
    return users, total


def create_user(db: Session, user_data: UserCreate) -> User:
    """Create a new user with hashed password."""
    user_dict = user_data.model_dump()
    password = user_dict.pop("password", None)

    user = User(**user_dict)
    if password:
        # Hash the password using bcrypt
        user.password_hash = hash_password(password)

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, user_data: UserUpdate) -> Optional[User]:
    """Update a user with optional password hashing."""
    user = get_user_by_id(db, user_id)
    if not user:
        return None

    update_dict = user_data.model_dump(exclude_unset=True)
    password = update_dict.pop("password", None)

    for field, value in update_dict.items():
        setattr(user, field, value)

    if password:
        # Hash the password using bcrypt
        user.password_hash = hash_password(password)

    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int) -> bool:
    """Soft delete a user."""
    user = get_user_by_id(db, user_id)
    if not user:
        return False

    # Soft delete: mark as deleted instead of removing from DB
    user.is_deleted = True
    user.deleted_at = datetime.now(timezone.utc)

    db.commit()
    return True


def restore_user(db: Session, user_id: int) -> Optional[User]:
    """Restore a soft-deleted user."""
    user = get_user_by_id(db, user_id)
    if not user:
        return None

    user.is_deleted = False
    user.deleted_at = None

    db.commit()
    db.refresh(user)
    return user


def permanently_delete_user(db: Session, user_id: int) -> bool:
    """Permanently delete a user from database."""
    user = get_user_by_id(db, user_id)
    if not user:
        return False

    db.delete(user)
    db.commit()
    return True


def search_users(db: Session, query: str, limit: int = 10) -> list[User]:
    """
    Search users by name or email (case-insensitive).

    Used for @mention autocomplete in comments.
    Only returns non-deleted users.

    Args:
        db: Database session
        query: Search query (partial name or email)
        limit: Maximum number of results (default: 10)

    Returns:
        List of matching users
    """
    stmt = (
        select(User)
        .where(User.is_deleted.is_(False))
        .where(or_(User.name.ilike(f"%{query}%"), User.email.ilike(f"%{query}%")))
        .limit(limit)
    )
    result = db.execute(stmt)
    return list(result.scalars().all())
