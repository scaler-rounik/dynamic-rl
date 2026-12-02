"""Authentication API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.user import UserResponse
from app.services import user_service
from app.utils.security import verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    """Login request schema."""

    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    """Login response schema."""

    message: str
    user: UserResponse


@router.post("/login", response_model=LoginResponse)
def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
) -> LoginResponse:
    """
    Authenticate user with email and password.

    ⚠️ SECURITY WARNING: This endpoint is for development/testing only!

    This endpoint returns user data directly without proper session management
    or JWT tokens. DO NOT use this in production without implementing:
    - JWT token generation and validation
    - Refresh token mechanism
    - Token expiration and revocation
    - Secure token storage (httpOnly cookies or secure headers)

    Returns user information if credentials are valid.
    In production, this should return a JWT token instead.
    """
    # Get user by email
    user = user_service.get_user_by_email(db, login_data.email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    # Check if user has a password hash
    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User has no password set",
        )

    # Verify password
    if not verify_password(login_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    # TODO: CRITICAL - Implement JWT token generation before production deployment
    # Example implementation:
    #   from app.utils.security import create_access_token
    #   access_token = create_access_token(data={"sub": user.email, "user_id": user.id})
    #   return {"access_token": access_token, "token_type": "bearer"}

    # TEMPORARY: Returning user data directly (NOT SECURE FOR PRODUCTION)
    return LoginResponse(message="Login successful", user=UserResponse.model_validate(user))
