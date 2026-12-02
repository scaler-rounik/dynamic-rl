"""User profile service."""

from __future__ import annotations

import hashlib

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User, UserLicense, UserLinkedAccount, UserSession
from app.schemas.user import (
    LicenseItem,
    LinkedAccountItem,
    SessionItem,
    UserProfileRead,
    UserProfileUpdate,
)


def account_number(user_id: int) -> str:
    """Stable, realistic-looking 10-digit account number derived from a hash of the user id (no visible sequence)."""
    digest = hashlib.sha256(f"zoom-account:{user_id}".encode()).hexdigest()
    return str(1_000_000_000 + int(digest[:15], 16) % 9_000_000_000)


def update_profile(
    db: Session, user_id: int, payload: UserProfileUpdate
) -> UserProfileRead:
    user = db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    data = payload.model_dump(exclude_unset=True)
    for field in (
        "first_name",
        "last_name",
        "display_name",
        "name_pronunciation",
        "phone",
        "phone_country_code",
        "phone_label",
        "zmail",
        "time_zone",
        "date_format",
        "time_format",
        "pmi",
        "host_key",
        "location",
        "company",
        "department",
        "job_title",
        "manager",
    ):
        if field in data:
            setattr(user, field, data[field] or None)

    if "pmi_use_for_instant" in data:
        user.pmi_use_for_instant = 1 if data["pmi_use_for_instant"] else 0

    db.commit()
    db.refresh(user)
    return get_profile(db, user_id)


def get_profile(db: Session, user_id: int) -> UserProfileRead:
    user = db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    licenses = list(
        db.execute(
            select(UserLicense)
            .where(UserLicense.user_id == user.id)
            .order_by(UserLicense.id.asc())
        ).scalars()
    )
    linked = list(
        db.execute(
            select(UserLinkedAccount)
            .where(UserLinkedAccount.user_id == user.id)
            .order_by(UserLinkedAccount.id.asc())
        ).scalars()
    )
    sessions = list(
        db.execute(
            select(UserSession)
            .where(UserSession.user_id == user.id)
            .order_by(UserSession.last_login_at.desc())
        ).scalars()
    )

    pmi_link = (
        f"/j/{user.pmi}?pwd={user.pmi_passcode}"
        if user.pmi_passcode
        else f"/j/{user.pmi}"
    )

    return UserProfileRead(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        first_name=user.first_name,
        last_name=user.last_name,
        phone=user.phone,
        phone_country_code=user.phone_country_code,
        phone_label=user.phone_label,
        zmail=user.zmail,
        location=user.location,
        company=user.company,
        department=user.department,
        job_title=user.job_title,
        manager=user.manager,
        name_pronunciation=user.name_pronunciation,
        language=user.language,
        time_zone=user.time_zone,
        date_format=user.date_format,
        time_format=user.time_format,
        plan_type=user.plan_type,
        plan_label=user.plan_label,
        pmi=user.pmi,
        pmi_passcode=user.pmi_passcode,
        pmi_use_for_instant=bool(user.pmi_use_for_instant),
        host_key=user.host_key,
        sign_in_email=user.sign_in_email or user.email,
        avatar_url=user.avatar_url or None,
        avatar_initials_color=user.avatar_initials_color,
        is_account_owner=bool(user.is_account_owner),
        account_no=account_number(user.id),
        direct_chat_link=(
            f"/launch/chat?src=direct_chat_link&email={user.email}"
        ),
        pmi_invite_link=pmi_link,
        licenses=[
            LicenseItem(
                product=lic.product, status=lic.status, capacity=lic.capacity
            )
            for lic in licenses
        ],
        linked_accounts=[LinkedAccountItem(provider=a.provider) for a in linked],
        sessions=[
            SessionItem(
                id=s.id,
                device_name=s.device_name,
                device_version=s.device_version,
                os=s.os,
                last_login_location=s.last_login_location,
                last_login_at=s.last_login_at.isoformat() if s.last_login_at else None,
                is_current=bool(s.is_current),
            )
            for s in sessions
        ],
    )
