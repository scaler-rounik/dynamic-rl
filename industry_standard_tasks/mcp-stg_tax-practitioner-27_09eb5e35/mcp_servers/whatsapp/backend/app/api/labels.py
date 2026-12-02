"""Label list endpoints — used by the chat-list filter chips."""

from __future__ import annotations

import re
import secrets
from typing import Optional

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import BroadcastListLabel, ChatLabel, Label
from app.schemas.whatsapp import LabelSchema

router = APIRouter(prefix="/v1", tags=["labels"])


_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class CreateLabelRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    dot_color: str = Field(default="#90a841")
    chat_ids: list[str] = Field(default_factory=list)


@router.get("/labels", response_model=list[LabelSchema])
def list_labels(db: Session = DbSession) -> list[Label]:
    return (
        db.query(Label)
        .filter(Label.owner_user_id == get_current_user_id())
        .order_by(Label.position.asc(), Label.name.asc())
        .all()
    )


@router.post("/labels", response_model=LabelSchema, status_code=201)
def create_label(body: CreateLabelRequest, db: Session = DbSession) -> Label:
    owner_id = get_current_user_id()
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="name required")
    dot_color = body.dot_color.strip()
    if not _HEX_RE.match(dot_color):
        raise HTTPException(status_code=422, detail="dot_color must be #rrggbb")

    existing = (
        db.query(Label)
        .filter(Label.owner_user_id == owner_id, Label.name == name)
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="label name already exists")

    next_position = (
        db.query(func.coalesce(func.max(Label.position), -1))
        .filter(Label.owner_user_id == owner_id)
        .scalar()
        + 1
    )

    label = Label(
        id=f"lbl_{secrets.token_hex(8)}",
        owner_user_id=owner_id,
        name=name,
        color=0,
        dot_color=dot_color,
        position=next_position,
        is_predefined=False,
    )
    db.add(label)
    db.flush()

    for chat_id in dict.fromkeys(body.chat_ids):
        db.add(ChatLabel(chat_id=chat_id, label_id=label.id))

    db.commit()
    db.refresh(label)
    return label


class ReorderLabelsRequest(BaseModel):
    """POST /labels/reorder — write a new ordering for the owner's labels.

    `label_ids` is the user-confirmed sequence (top → bottom in the Manage
    Lists panel). Predefined labels are kept at their current positions; we
    only reassign positions for user-created rows. Any label_id that doesn't
    belong to the owner is silently dropped."""

    label_ids: list[str] = Field(default_factory=list)


@router.post("/labels/reorder", response_model=list[LabelSchema])
def reorder_labels(
    body: ReorderLabelsRequest, db: Session = DbSession
) -> list[Label]:
    owner_id = get_current_user_id()
    owned = (
        db.query(Label)
        .filter(Label.owner_user_id == owner_id, Label.is_predefined.is_(False))
        .all()
    )
    by_id = {label.id: label for label in owned}
    next_pos = 0
    seen: set[str] = set()
    for lid in body.label_ids:
        label = by_id.get(lid)
        if label is None or lid in seen:
            continue
        label.position = next_pos
        next_pos += 1
        seen.add(lid)
    # Any owner-owned labels the client didn't include (added since the
    # picker rendered, etc.) keep their relative order but land after the
    # explicitly-ordered ones — sort by previous position for stability.
    leftovers = sorted(
        (label for label in owned if label.id not in seen),
        key=lambda label: label.position,
    )
    for label in leftovers:
        label.position = next_pos
        next_pos += 1
    db.commit()
    return (
        db.query(Label)
        .filter(Label.owner_user_id == owner_id)
        .order_by(Label.position.asc(), Label.name.asc())
        .all()
    )


class UpdateLabelRequest(BaseModel):
    """PATCH /labels/{id} — every field optional; only what's sent is applied."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    dot_color: Optional[str] = None
    chat_ids: Optional[list[str]] = None


@router.patch("/labels/{label_id}", response_model=LabelSchema)
def update_label(
    label_id: str, body: UpdateLabelRequest, db: Session = DbSession
) -> Label:
    owner_id = get_current_user_id()
    label = (
        db.query(Label)
        .filter(Label.id == label_id, Label.owner_user_id == owner_id)
        .first()
    )
    if label is None:
        raise HTTPException(status_code=404, detail=f"Label '{label_id}' not found")
    if label.is_predefined:
        raise HTTPException(status_code=409, detail="predefined labels are read-only")

    if body.name is not None:
        new_name = body.name.strip()
        if not new_name:
            raise HTTPException(status_code=422, detail="name required")
        if new_name != label.name:
            clash = (
                db.query(Label)
                .filter(
                    Label.owner_user_id == owner_id,
                    Label.name == new_name,
                    Label.id != label.id,
                )
                .first()
            )
            if clash is not None:
                raise HTTPException(status_code=409, detail="label name already exists")
            label.name = new_name

    if body.dot_color is not None:
        dot_color = body.dot_color.strip()
        if not _HEX_RE.match(dot_color):
            raise HTTPException(status_code=422, detail="dot_color must be #rrggbb")
        label.dot_color = dot_color

    if body.chat_ids is not None:
        wanted = list(dict.fromkeys(body.chat_ids))
        db.query(ChatLabel).filter(ChatLabel.label_id == label.id).delete(
            synchronize_session=False
        )
        for cid in wanted:
            db.add(ChatLabel(chat_id=cid, label_id=label.id))

    db.commit()
    db.refresh(label)
    return label


@router.delete("/labels/{label_id}", status_code=204, response_class=Response)
def delete_label(label_id: str, db: Session = DbSession) -> Response:
    """Remove a user-created label and detach it from every chat / audience
    that referenced it. Predefined labels are immutable — return 409 so the
    frontend can keep the row visible with a sensible toast."""
    owner_id = get_current_user_id()
    label = (
        db.query(Label)
        .filter(Label.id == label_id, Label.owner_user_id == owner_id)
        .first()
    )
    if label is None:
        raise HTTPException(status_code=404, detail=f"Label '{label_id}' not found")
    if label.is_predefined:
        raise HTTPException(status_code=409, detail="predefined labels are read-only")
    # Detach from join tables FIRST so the parent DELETE doesn't trip a FK
    # restriction. ChatLabel + BroadcastListLabel both reference this id.
    db.query(ChatLabel).filter(ChatLabel.label_id == label.id).delete(
        synchronize_session=False
    )
    db.query(BroadcastListLabel).filter(
        BroadcastListLabel.label_id == label.id
    ).delete(synchronize_session=False)
    db.delete(label)
    db.commit()
    return Response(status_code=204)
