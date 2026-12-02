"""User API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.user import UserCreate, UserListResponse, UserResponse, UserUpdate
from app.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserListResponse)
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    include_deleted: bool = Query(False),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """List all users with pagination."""
    users, total = user_service.get_users(
        db, skip=skip, limit=limit, include_deleted=include_deleted
    )
    return UserListResponse(
        users=[UserResponse.model_validate(user) for user in users], total=total
    )


@router.get("/search", response_model=UserListResponse)
def search_users(
    query: str = Query(..., min_length=1, description="Search query for name or email"),
    limit: int = Query(10, ge=1, le=50, description="Maximum number of results"),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """
    Search users by name or email (case-insensitive).

    Used for @mention autocomplete in comments.
    Only returns non-deleted users.

    Example: GET /api/users/search?query=john
    Returns users with "john" in their name or email.
    """
    users = user_service.search_users(db, query, limit)
    return UserListResponse(
        users=[UserResponse.model_validate(user) for user in users], total=len(users)
    )


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Get a user by ID."""
    user = user_service.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(user)


@router.get("/email/{email}", response_model=UserResponse)
def get_user_by_email(
    email: str,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Get a user by email."""
    user = user_service.get_user_by_email(db, email)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(user)


@router.post("", response_model=UserResponse, status_code=201)
def create_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
) -> UserResponse:
    """
    Create a new user.

    If a soft-deleted user with the same email exists, it will be restored
    and updated with the new data instead of creating a duplicate.
    """
    # Check if user with email already exists
    existing = user_service.get_user_by_email(db, user_data.email)
    if existing:
        # If user is soft-deleted, restore and update them
        if existing.is_deleted:
            # Restore the user
            existing.is_deleted = False
            existing.deleted_at = None

            # Update with new data
            update_dict = user_data.model_dump(exclude_unset=True)
            password = update_dict.pop("password", None)

            for field, value in update_dict.items():
                if field != "email":  # Don't update email as it's the same
                    setattr(existing, field, value)

            if password:
                from app.utils.security import hash_password

                existing.password_hash = hash_password(password)

            db.commit()
            db.refresh(existing)
            return UserResponse.model_validate(existing)
        else:
            # User exists and is not deleted - cannot create duplicate
            raise HTTPException(status_code=400, detail="User with this email already exists")

    # No existing user - create new one
    user = user_service.create_user(db, user_data)
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update a user."""
    user = user_service.update_user(db, user_id, user_data)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(user)


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Soft delete a user."""
    success = user_service.delete_user(db, user_id)
    if not success:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User soft deleted successfully"}


@router.post("/{user_id}/restore", response_model=UserResponse)
def restore_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Restore a soft-deleted user."""
    user = user_service.restore_user(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(user)


@router.delete("/{user_id}/permanent")
def permanently_delete_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a user from database."""
    success = user_service.permanently_delete_user(db, user_id)
    if not success:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User permanently deleted"}
