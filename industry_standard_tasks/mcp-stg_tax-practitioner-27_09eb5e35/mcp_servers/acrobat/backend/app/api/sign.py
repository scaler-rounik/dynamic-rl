"""Public recipient sign-portal endpoints.

These routes are deliberately un-namespaced under ``/sign`` (i.e. NOT under
``/v1`` or behind any sender-side scoping) so that when authentication is
introduced later it remains explicit which surface is meant to be reachable
by un-authenticated recipients.
"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.schemas.sign import (
    SignCompleteRequest,
    SignDeclineRequest,
    SignViewSchema,
)
from app.services import sign_service

router = APIRouter(prefix="/sign", tags=["sign"])


@router.get("/{token}", response_model=SignViewSchema)
def view_sign(token: str, db: Session = DbSession) -> SignViewSchema:
    """Render the recipient's portal view for a sign token."""
    return sign_service.get_sign_view(db, token)


@router.post("/{token}/complete", response_model=SignViewSchema)
def complete_sign(
    token: str,
    payload: SignCompleteRequest,
    db: Session = DbSession,
) -> SignViewSchema:
    """Submit field values, mark this recipient signed, roll up status."""
    return sign_service.complete_sign(db, token, payload)


@router.post("/{token}/decline", response_model=SignViewSchema)
def decline_sign(
    token: str,
    payload: SignDeclineRequest | None = None,
    db: Session = DbSession,
) -> SignViewSchema:
    """Decline this agreement on behalf of the token's recipient."""
    return sign_service.decline_sign(db, token, payload or SignDeclineRequest())
