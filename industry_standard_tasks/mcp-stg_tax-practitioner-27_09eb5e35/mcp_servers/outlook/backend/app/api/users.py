"""Users API endpoints."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.user import User

router = APIRouter(prefix="/users", tags=["users"])


class UserResponse(BaseModel):
    """Schema for user response."""

    id: int
    email: str
    name: str
    profile_picture_url: str | None

    class Config:
        from_attributes = True


@router.get("/me", response_model=UserResponse)
def get_current_user(
    db: Session = Depends(get_db),
) -> UserResponse:
    """Get the current user (first user in the database for demo purposes)."""
    # In a real app, this would use authentication to get the current user
    user = db.query(User).first()

    if not user:
        # Return a default user if none exists
        return UserResponse(
            id=1,
            email="user@outlook.com",
            name="User",
            profile_picture_url=None,
        )

    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        profile_picture_url=user.profile_picture_url,
    )
