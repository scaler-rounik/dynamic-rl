"""Contacts endpoint — list contacts (optionally only the saved address book)
and create new ones.

`GET /contacts` backs both the chats pickers (new chat / add members / etc.)
and the Status privacy contact pickers ("My contacts except…" / "Only share
with…"); pass `my_contacts_only=true` for the latter to restrict the list to
saved address-book contacts. `POST /contacts` creates a contact + its 1:1 chat.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models.chats import Chat
from app.models.contacts import Contact
from app.schemas.whatsapp import ChatListItem, ContactSchema

router = APIRouter(prefix="/v1", tags=["contacts"])


@router.get("/contacts", response_model=list[ContactSchema])
def list_contacts(
    db: Session = DbSession,
    my_contacts_only: bool = Query(
        False, description="Only return saved address-book contacts."
    ),
) -> list[ContactSchema]:
    """Return contacts ordered by display name (case-insensitive)."""
    owner_id = get_current_user_id()
    q = db.query(Contact).filter(
        Contact.owner_user_id == owner_id, Contact.is_blocked.is_(False)
    )
    if my_contacts_only:
        q = q.filter(Contact.is_my_contact.is_(True))
    rows = q.all()

    def sort_key(c: Contact) -> tuple[int, str]:
        name = c.saved_name or c.push_name or c.phone_e164 or c.jid or ""
        first = name.strip()[:1].upper() if name.strip() else ""
        # Letters first (group 0), non-letters after (group 1)
        is_letter = first.isalpha()
        return (0 if is_letter else 1, name.lower())

    rows.sort(key=sort_key)
    return [ContactSchema.model_validate(c, from_attributes=True) for c in rows]


def _name_sort_key(c: Contact) -> tuple[int, str]:
    name = c.saved_name or c.push_name or c.phone_e164 or c.jid or ""
    first = name.strip()[:1].upper() if name.strip() else ""
    return (0 if first.isalpha() else 1, name.lower())


@router.get("/contacts/blocked", response_model=list[ContactSchema])
def list_blocked_contacts(db: Session = DbSession) -> list[ContactSchema]:
    """Return the owner's blocked contacts (powers the Blocked-contacts list)."""
    owner_id = get_current_user_id()
    rows = (
        db.query(Contact)
        .filter(Contact.owner_user_id == owner_id, Contact.is_blocked.is_(True))
        .all()
    )
    rows.sort(key=_name_sort_key)
    return [ContactSchema.model_validate(c, from_attributes=True) for c in rows]


def _set_blocked(contact_id: str, blocked: bool, db: Session) -> ContactSchema:
    owner_id = get_current_user_id()
    contact = (
        db.query(Contact)
        .filter(Contact.id == contact_id, Contact.owner_user_id == owner_id)
        .one_or_none()
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    contact.is_blocked = blocked
    db.commit()
    db.refresh(contact)
    return ContactSchema.model_validate(contact, from_attributes=True)


@router.post("/contacts/{contact_id}/block", response_model=ContactSchema)
def block_contact(contact_id: str, db: Session = DbSession) -> ContactSchema:
    """Block a contact (Add blocked contact / chat header). Idempotent."""
    return _set_blocked(contact_id, True, db)


@router.post("/contacts/{contact_id}/unblock", response_model=ContactSchema)
def unblock_contact(contact_id: str, db: Session = DbSession) -> ContactSchema:
    """Unblock a contact (the "X" on a Blocked-contacts row). Idempotent."""
    return _set_blocked(contact_id, False, db)


class CreateContactRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: Optional[str] = Field(default=None, max_length=80)
    country_code: str = Field(min_length=2, max_length=6)  # "+91"
    # 2-letter ISO of the selected country (e.g. "US"). Optional for backwards
    # compatibility with old clients that only send the dial code.
    country_iso: Optional[str] = Field(default=None, min_length=2, max_length=2)
    phone: str = Field(min_length=4, max_length=20)         # digits only
    sync: bool = False


@router.post("/contacts", response_model=ChatListItem)
def create_contact(body: CreateContactRequest, db: Session = DbSession) -> ChatListItem:
    """Create a new contact + its 1:1 chat, return the chat list item so the
    caller can immediately open the conversation."""
    owner_id = get_current_user_id()
    dial = body.country_code.lstrip("+")
    digits = "".join(ch for ch in body.phone if ch.isdigit())
    if not digits:
        raise HTTPException(status_code=400, detail="phone must contain digits")
    phone_e164 = f"+{dial}{digits}"
    jid = f"{dial}{digits}@s.whatsapp.net"
    first_clean = body.first_name.strip()
    if not first_clean:
        raise HTTPException(status_code=422, detail="first_name cannot be blank")
    last_clean = (body.last_name or "").strip() or None
    saved = (first_clean + (" " + last_clean if last_clean else "")).strip()

    # If we already have a contact/chat for this jid, return its chat — keeps
    # the "open the chat after save" UX correct on duplicate submits.
    existing_contact = (
        db.query(Contact)
        .filter(Contact.owner_user_id == owner_id, Contact.jid == jid)
        .one_or_none()
    )
    if existing_contact:
        chat = (
            db.query(Chat)
            .filter(Chat.owner_user_id == owner_id, Chat.contact_id == existing_contact.id)
            .one_or_none()
        )
        if chat:
            return ChatListItem.model_validate(
                _chat_to_list_item(chat, existing_contact), from_attributes=False
            )

    now = datetime.utcnow()
    contact = Contact(
        id=uuid.uuid4().hex,
        owner_user_id=owner_id,
        jid=jid,
        phone_e164=phone_e164,
        country_iso=(body.country_iso.upper() if body.country_iso else None),
        saved_name=saved,
        first_name=first_clean,
        last_name=last_clean,
        is_business=False,
        is_verified=False,
        is_blocked=False,
        is_my_contact=True,
        is_wa_contact=True,
        sync_state="synced" if body.sync else "unknown",
        created_at=now,
    )
    db.add(contact)
    db.flush()

    chat = Chat(
        id=uuid.uuid4().hex,
        owner_user_id=owner_id,
        jid=jid,
        type="individual",
        title=saved,
        contact_id=contact.id,
        unread_count=0,
        is_favorite=False,
        is_pinned=False,
        is_archived=False,
        last_activity_at=now,
        created_at=now,
    )
    db.add(chat)
    db.commit()
    db.refresh(chat)
    db.refresh(contact)
    return ChatListItem.model_validate(_chat_to_list_item(chat, contact), from_attributes=False)


class UpdateContactRequest(BaseModel):
    """Payload for PATCH /contacts/{id} — only fields you want to change.

    All four fields are required by the edit form (which always shows them
    pre-filled), so we treat them as the new full state of the contact."""

    first_name: str = Field(min_length=1, max_length=80)
    last_name: Optional[str] = Field(default=None, max_length=80)
    country_code: str = Field(min_length=2, max_length=6)
    # 2-letter ISO of the selected country. Without this the backend cannot
    # disambiguate (e.g.) +1 US vs +1 CA on re-open.
    country_iso: Optional[str] = Field(default=None, min_length=2, max_length=2)
    phone: str = Field(min_length=4, max_length=20)


@router.patch("/contacts/{contact_id}", response_model=ContactSchema)
def update_contact(
    contact_id: str, body: UpdateContactRequest, db: Session = DbSession
) -> ContactSchema:
    """Update the saved name and phone number for an existing contact.

    Also keeps the associated individual chat's title in sync so the chat-list
    label refreshes immediately."""
    owner_id = get_current_user_id()
    contact = (
        db.query(Contact)
        .filter(Contact.id == contact_id, Contact.owner_user_id == owner_id)
        .one_or_none()
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")

    dial = body.country_code.lstrip("+")
    digits = "".join(ch for ch in body.phone if ch.isdigit())
    if not digits:
        raise HTTPException(status_code=400, detail="phone must contain digits")
    new_phone = f"+{dial}{digits}"
    new_jid = f"{dial}{digits}@s.whatsapp.net"
    new_first = body.first_name.strip()
    if not new_first:
        raise HTTPException(status_code=422, detail="first_name cannot be blank")
    new_last = (body.last_name or "").strip() or None
    new_saved = (new_first + (" " + new_last if new_last else "")).strip()

    if new_jid != contact.jid:
        clash = (
            db.query(Contact)
            .filter(
                Contact.owner_user_id == owner_id,
                Contact.jid == new_jid,
                Contact.id != contact.id,
            )
            .one_or_none()
        )
        if clash is not None:
            raise HTTPException(
                status_code=409, detail="Another contact already uses this number"
            )

    contact.saved_name = new_saved
    contact.first_name = new_first
    contact.last_name = new_last
    contact.phone_e164 = new_phone
    contact.jid = new_jid
    if body.country_iso is not None:
        contact.country_iso = body.country_iso.upper()

    chat = (
        db.query(Chat)
        .filter(Chat.owner_user_id == owner_id, Chat.contact_id == contact.id)
        .one_or_none()
    )
    if chat is not None:
        chat.jid = new_jid
        chat.title = new_saved

    db.commit()
    db.refresh(contact)
    return ContactSchema.model_validate(contact, from_attributes=True)


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: str, db: Session = DbSession) -> Response:
    """Hard-delete a contact and its 1:1 chat (and that chat's messages, via
    cascade). The View-all modal's trash icon calls this when the user
    confirms the destructive action."""
    owner_id = get_current_user_id()
    contact = (
        db.query(Contact)
        .filter(Contact.id == contact_id, Contact.owner_user_id == owner_id)
        .one_or_none()
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")

    chat = (
        db.query(Chat)
        .filter(Chat.owner_user_id == owner_id, Chat.contact_id == contact.id)
        .one_or_none()
    )
    if chat is not None:
        db.delete(chat)
    db.delete(contact)
    db.commit()
    return Response(status_code=204)


def _chat_to_list_item(chat: Chat, contact: Contact) -> dict:
    return {
        "id": chat.id,
        "type": "individual",
        "title": chat.title or contact.saved_name or contact.jid,
        "profile_picture_url": contact.profile_picture_url,
        "last_message_preview": None,
        "last_activity_at": chat.last_activity_at,
        "unread_count": 0,
        "is_archived": False,
        "is_muted": False,
        "muted_until": None,
        "contact": ContactSchema.model_validate(contact, from_attributes=True),
    }
