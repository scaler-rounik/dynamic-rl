"""User endpoints — `me` returns the signed-in business owner."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import BusinessProfile, User
from app.schemas.whatsapp import (
    AccountProfileUpdate,
    BusinessProfileUpdate,
    UserSchema,
)

router = APIRouter(prefix="/v1", tags=["users"])


@router.get("/users/me", response_model=UserSchema)
def get_me(db: Session = DbSession) -> User:
    user = db.query(User).filter(User.id == get_current_user_id()).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Current user not found")
    return user


@router.patch(
    "/users/me/business-profile",
    response_model=UserSchema,
    summary="Update business profile / Business details",
    response_description="The signed-in user with the updated business profile.",
    responses={
        200: {"description": "Business profile updated."},
        404: {"description": "Current user not found."},
        422: {"description": "Validation error — e.g. an incorrectly-formatted phone number."},
    },
)
def update_business_profile(
    payload: BusinessProfileUpdate, db: Session = DbSession
) -> User:
    """Upsert the India "Business details" compliance fields (and address) on the
    signed-in business. Each catalogue inline-edit row PATCHes a single field.
    A malformed ``customer_care_phone`` is rejected with 422 ("Incorrect phone
    number format"). Once every required field is set,
    ``business_profile.business_details_complete`` flips to true and catalogue
    item creation is unblocked."""
    user = (
        db.query(User)
        .options(joinedload(User.business_profile))
        .filter(User.id == get_current_user_id())
        .first()
    )
    if user is None:
        raise HTTPException(status_code=404, detail="Current user not found")

    profile = user.business_profile
    if profile is None:
        profile = BusinessProfile(user_id=user.id)
        db.add(profile)

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(user)
    # On the first PATCH (profile just created), SQLAlchemy's joinedload loaded
    # `business_profile` as None before the INSERT.  With expire_on_commit=False
    # the relationship may not be rehydrated by db.refresh(user).  Explicitly
    # re-attach so the returned User serializes the just-saved profile rather
    # than null (which would stale the frontend's SWR cache on first save).
    user.business_profile = profile
    return user


@router.patch(
    "/users/me",
    response_model=UserSchema,
    summary="Update the signed-in account's name + avatar",
    response_description="The signed-in user with the updated display name / avatar.",
    responses={
        200: {"description": "Account profile updated."},
        404: {"description": "Current user not found."},
        422: {"description": "Validation error."},
    },
)
def update_me(payload: AccountProfileUpdate, db: Session = DbSession) -> User:
    """Update the owner's account-level profile fields shown on the Business
    profile screen — the display name (``verified_name``) and avatar
    (``profile_picture_url``). Only fields present in the body are changed."""
    user = db.query(User).filter(User.id == get_current_user_id()).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Current user not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user
