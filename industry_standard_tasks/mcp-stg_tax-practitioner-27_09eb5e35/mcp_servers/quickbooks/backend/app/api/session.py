"""Who is signed in, and which optional product areas this deployment unlocks.

The QuickBooks schema is a single company file with no users table, so the
signed-in person's name comes from, in order:

1. a ``users`` row whose id is ``settings.current_user_id``, when a seed ships
   one (columns ``first_name``/``last_name``, or a single ``name``);
2. ``RL_ENV_CURRENT_USER_NAME`` (``settings.current_user_name``).

With neither, the user is anonymous and the UI greets without a name.

Feature flags are deployment config, default off:

- ``RL_ENV_PAYROLL_ENABLED`` unlocks the Payroll area (otherwise shown as a
  locked premium upsell, as in QBO without a payroll subscription).
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_settings

router = APIRouter(prefix="/session", tags=["session"])


class SessionUser(BaseModel):
    """The signed-in user as the UI shows them."""

    id: str = Field(description="Acting user id (apps.<app>.login.user_id).", examples=["1"])
    first_name: str | None = Field(default=None, examples=["Talinys"])
    last_name: str | None = Field(default=None, examples=["Wynestavando"])
    display_name: str | None = Field(default=None, examples=["Talinys Wynestavando"])
    initials: str | None = Field(default=None, description="Avatar letters.", examples=["TW"])


class SessionFeatures(BaseModel):
    """Optional product areas enabled for this deployment."""

    payroll: bool = Field(default=False, description="Payroll area unlocked (RL_ENV_PAYROLL_ENABLED).")


class SessionResponse(BaseModel):
    user: SessionUser
    features: SessionFeatures


def _split(full_name: str) -> tuple[str | None, str | None]:
    parts = full_name.split()
    if not parts:
        return None, None
    return parts[0], (" ".join(parts[1:]) or None)


def _name_from_users_table(db: Session, user_id: str) -> tuple[str | None, str | None]:
    """First/last name from a seeded ``users`` table, if the seed has one."""
    try:
        if not inspect(db.get_bind()).has_table("users"):
            return None, None
        columns = {c["name"] for c in inspect(db.get_bind()).get_columns("users")}
        if {"first_name", "last_name"} <= columns:
            row = db.execute(
                text("SELECT first_name, last_name FROM users WHERE id = :id"), {"id": user_id}
            ).first()
            if row and (row[0] or row[1]):
                return (row[0] or None), (row[1] or None)
        for column in ("display_name", "full_name", "name"):
            if column in columns:
                row = db.execute(
                    text(f"SELECT {column} FROM users WHERE id = :id"), {"id": user_id}
                ).first()
                if row and row[0]:
                    return _split(str(row[0]))
    except SQLAlchemyError:
        pass
    return None, None


def _initials(first: str | None, last: str | None) -> str | None:
    letters = "".join(part[0] for part in (first, last) if part)
    return letters.upper() or None


@router.get("", response_model=SessionResponse)
def get_session(db: Session = DbSession) -> SessionResponse:
    """Return the signed-in user and the deployment's feature flags."""
    settings = get_settings()
    user_id = str(settings.current_user_id)
    first, last = _name_from_users_table(db, user_id)
    if not (first or last) and settings.current_user_name.strip():
        first, last = _split(settings.current_user_name.strip())
    display = " ".join(p for p in (first, last) if p) or None
    return SessionResponse(
        user=SessionUser(
            id=user_id,
            first_name=first,
            last_name=last,
            display_name=display,
            initials=_initials(first, last),
        ),
        features=SessionFeatures(payroll=settings.payroll_enabled),
    )
