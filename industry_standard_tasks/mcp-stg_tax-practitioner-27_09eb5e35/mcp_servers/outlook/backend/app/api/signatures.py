"""Signatures API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.signature import Signature
from app.schemas.signature import SignatureCreate, SignatureResponse, SignatureUpdate

router = APIRouter(prefix="/signatures", tags=["signatures"])


@router.get("", response_model=list[SignatureResponse])
def list_signatures(
    db: Session = Depends(get_db),
) -> list[SignatureResponse]:
    """List all signatures for the current user."""
    user_id = get_current_user_id(db)
    signatures = (
        db.query(Signature)
        .filter(Signature.user_id == user_id)
        .order_by(Signature.created_at.desc())
        .all()
    )
    return [SignatureResponse.model_validate(sig) for sig in signatures]


@router.post("", response_model=SignatureResponse, status_code=status.HTTP_201_CREATED)
def create_signature(
    payload: SignatureCreate,
    db: Session = Depends(get_db),
) -> SignatureResponse:
    """Create a new signature."""
    user_id = get_current_user_id(db)

    # If setting as default for new messages, clear other defaults
    if payload.is_default_new:
        db.query(Signature).filter(
            Signature.user_id == user_id,
            Signature.is_default_new == True,  # noqa: E712
        ).update({"is_default_new": False})

    # If setting as default for replies, clear other defaults
    if payload.is_default_reply:
        db.query(Signature).filter(
            Signature.user_id == user_id,
            Signature.is_default_reply == True,  # noqa: E712
        ).update({"is_default_reply": False})

    signature = Signature(
        user_id=user_id,
        name=payload.name,
        content_html=payload.content_html,
        is_default_new=payload.is_default_new,
        is_default_reply=payload.is_default_reply,
    )
    db.add(signature)
    db.commit()
    db.refresh(signature)

    return SignatureResponse.model_validate(signature)


@router.get("/{signature_id}", response_model=SignatureResponse)
def get_signature(
    signature_id: int,
    db: Session = Depends(get_db),
) -> SignatureResponse:
    """Get a specific signature by ID."""
    user_id = get_current_user_id(db)
    signature = (
        db.query(Signature)
        .filter(Signature.id == signature_id, Signature.user_id == user_id)
        .first()
    )

    if not signature:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signature not found",
        )

    return SignatureResponse.model_validate(signature)


@router.patch("/{signature_id}", response_model=SignatureResponse)
def update_signature(
    signature_id: int,
    payload: SignatureUpdate,
    db: Session = Depends(get_db),
) -> SignatureResponse:
    """Update an existing signature."""
    user_id = get_current_user_id(db)
    signature = (
        db.query(Signature)
        .filter(Signature.id == signature_id, Signature.user_id == user_id)
        .first()
    )

    if not signature:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signature not found",
        )

    # If setting as default for new messages, clear other defaults
    if payload.is_default_new is True:
        db.query(Signature).filter(
            Signature.user_id == user_id,
            Signature.id != signature_id,
            Signature.is_default_new == True,  # noqa: E712
        ).update({"is_default_new": False})

    # If setting as default for replies, clear other defaults
    if payload.is_default_reply is True:
        db.query(Signature).filter(
            Signature.user_id == user_id,
            Signature.id != signature_id,
            Signature.is_default_reply == True,  # noqa: E712
        ).update({"is_default_reply": False})

    # Update fields if provided
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(signature, field, value)

    db.commit()
    db.refresh(signature)

    return SignatureResponse.model_validate(signature)


@router.delete("/{signature_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_signature(
    signature_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a signature."""
    user_id = get_current_user_id(db)
    signature = (
        db.query(Signature)
        .filter(Signature.id == signature_id, Signature.user_id == user_id)
        .first()
    )

    if not signature:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signature not found",
        )

    db.delete(signature)
    db.commit()


@router.patch("/{signature_id}/set-default-new", response_model=SignatureResponse)
def set_default_new(
    signature_id: int,
    db: Session = Depends(get_db),
) -> SignatureResponse:
    """Set a signature as default for new messages."""
    user_id = get_current_user_id(db)
    signature = (
        db.query(Signature)
        .filter(Signature.id == signature_id, Signature.user_id == user_id)
        .first()
    )

    if not signature:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signature not found",
        )

    # Clear other defaults
    db.query(Signature).filter(
        Signature.user_id == user_id,
        Signature.is_default_new == True,  # noqa: E712
    ).update({"is_default_new": False})

    signature.is_default_new = True
    db.commit()
    db.refresh(signature)

    return SignatureResponse.model_validate(signature)


@router.patch("/{signature_id}/set-default-reply", response_model=SignatureResponse)
def set_default_reply(
    signature_id: int,
    db: Session = Depends(get_db),
) -> SignatureResponse:
    """Set a signature as default for replies and forwards."""
    user_id = get_current_user_id(db)
    signature = (
        db.query(Signature)
        .filter(Signature.id == signature_id, Signature.user_id == user_id)
        .first()
    )

    if not signature:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signature not found",
        )

    # Clear other defaults
    db.query(Signature).filter(
        Signature.user_id == user_id,
        Signature.is_default_reply == True,  # noqa: E712
    ).update({"is_default_reply": False})

    signature.is_default_reply = True
    db.commit()
    db.refresh(signature)

    return SignatureResponse.model_validate(signature)


@router.delete("/defaults/new", status_code=status.HTTP_204_NO_CONTENT)
def clear_default_new(
    db: Session = Depends(get_db),
) -> None:
    """Clear the default signature for new messages."""
    user_id = get_current_user_id(db)
    db.query(Signature).filter(
        Signature.user_id == user_id,
        Signature.is_default_new == True,  # noqa: E712
    ).update({"is_default_new": False})
    db.commit()


@router.delete("/defaults/reply", status_code=status.HTTP_204_NO_CONTENT)
def clear_default_reply(
    db: Session = Depends(get_db),
) -> None:
    """Clear the default signature for replies and forwards."""
    user_id = get_current_user_id(db)
    db.query(Signature).filter(
        Signature.user_id == user_id,
        Signature.is_default_reply == True,  # noqa: E712
    ).update({"is_default_reply": False})
    db.commit()
