"""Service layer for User operations."""

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import User
from app.schemas.user import UserCreate, UserUpdate
from app.utils.security import hash_password, verify_password


def get_user(db: Session, user_id: int) -> User | None:
    """Get a user by ID."""
    stmt = select(User).where(User.id == user_id, User.is_deleted == False)  # noqa: E712
    return db.execute(stmt).scalar_one_or_none()


def get_user_by_email(db: Session, email: str) -> User | None:
    """Get a user by email."""
    stmt = select(User).where(User.email == email, User.is_deleted == False)  # noqa: E712
    return db.execute(stmt).scalar_one_or_none()


def get_users(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    include_deleted: bool = False,
) -> tuple[list[User], int]:
    """Get list of users with pagination."""
    base_query = select(User)
    if not include_deleted:
        base_query = base_query.where(User.is_deleted == False)  # noqa: E712

    # Count total
    count_stmt = select(User.id)
    if not include_deleted:
        count_stmt = count_stmt.where(User.is_deleted == False)  # noqa: E712
    total = len(list(db.execute(count_stmt).scalars().all()))

    # Get paginated results
    stmt = base_query.offset(skip).limit(limit).order_by(User.id)
    users = list(db.execute(stmt).scalars().all())

    return users, total


def search_users(
    db: Session,
    query: str,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[User], int]:
    """Search users by name or email."""
    search_term = f"%{query}%"
    base_query = select(User).where(
        User.is_deleted == False,  # noqa: E712
        or_(
            User.email.ilike(search_term),
            User.name.ilike(search_term),
        ),
    )

    # Count total
    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    # Get paginated results
    stmt = base_query.offset(skip).limit(limit).order_by(User.name)
    users = list(db.execute(stmt).scalars().all())

    return users, total


def create_user(db: Session, user_data: UserCreate) -> User:
    """Create a new user."""
    password_hash = None
    if user_data.password:
        password_hash = hash_password(user_data.password)

    user = User(
        email=user_data.email,
        name=user_data.name,
        avatar_url=user_data.avatar_url,
        password_hash=password_hash,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, user_data: UserUpdate) -> User | None:
    """Update a user."""
    user = get_user(db, user_id)
    if not user:
        return None

    update_data = user_data.model_dump(exclude_unset=True)

    # Handle password separately
    if "password" in update_data:
        password = update_data.pop("password")
        if password:
            user.password_hash = hash_password(password)

    for field, value in update_data.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    return user


def soft_delete_user(db: Session, user_id: int) -> User | None:
    """Soft delete a user."""
    user = get_user(db, user_id)
    if not user:
        return None

    user.is_deleted = True
    user.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(user)
    return user


def restore_user(db: Session, user_id: int) -> User | None:
    """Restore a soft-deleted user."""
    stmt = select(User).where(User.id == user_id, User.is_deleted == True)  # noqa: E712
    user = db.execute(stmt).scalar_one_or_none()
    if not user:
        return None

    user.is_deleted = False
    user.deleted_at = None
    db.commit()
    db.refresh(user)
    return user


def hard_delete_user(db: Session, user_id: int) -> bool:
    """Permanently delete a user."""
    stmt = select(User).where(User.id == user_id)
    user = db.execute(stmt).scalar_one_or_none()
    if not user:
        return False

    db.delete(user)
    db.commit()
    return True


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """Authenticate a user by email and password."""
    user = get_user_by_email(db, email)
    if not user or not user.password_hash:
        return None

    if not verify_password(password, user.password_hash):
        return None

    return user
