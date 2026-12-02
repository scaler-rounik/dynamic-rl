"""Pydantic schemas for message API responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MessageSender(BaseModel):
    """Schema for sender information in message responses."""

    id: int
    name: str
    email: str
    profile_picture_url: str | None

    class Config:
        from_attributes = True


class AttachmentSchema(BaseModel):
    """Schema for message attachments."""

    id: int
    filename: str
    content_type: str
    size_bytes: int
    is_inline: bool
    download_url: str | None = None

    class Config:
        from_attributes = True


class CategorySchema(BaseModel):
    """Schema for category information in message responses."""

    id: int
    name: str
    color: str

    class Config:
        from_attributes = True


class MessageListItem(BaseModel):
    """Schema for message list item response."""

    id: int
    thread_id: int
    sender: MessageSender
    # Needed so the inbox list can show recipient labels in Sent / Drafts
    # views ("foo@bar.com +1 other"). Empty list otherwise.
    recipients: list["MessageRecipientSchema"] = []
    subject: str
    snippet: str
    # Snippet of the immediately preceding message in the same thread, if
    # any. Used by the Sent view to show what the user is replying to
    # instead of the (often redundant) "Re: …" subject.
    previous_message_snippet: str | None = None
    is_read: bool
    is_flagged: bool
    is_pinned: bool
    pinned_at: datetime | None
    has_attachments: bool
    attachments: list[AttachmentSchema] = []
    sent_at: datetime | None
    created_at: datetime
    importance: str
    message_type: str = "new"  # 'new', 'reply', 'forward'
    categories: list[CategorySchema] = []
    snoozed_until: datetime | None = None
    # The folder this message lives in. Exposed so clients can gate
    # "Move to" options (right-click context menu, etc.) — moving an email
    # to the folder it already lives in is a no-op and should be disabled.
    folder_id: int | None = None
    folder_slug: str | None = None

    class Config:
        from_attributes = True


class MessageListResponse(BaseModel):
    """Schema for paginated message list response."""

    items: list[MessageListItem]
    total: int
    skip: int
    limit: int


class MessageRecipientSchema(BaseModel):
    """Schema for message recipient in detail response.

    The ORM columns are `recipient_email` / `recipient_name` / `recipient_type`
    (`models/message_recipient.py`); this schema exposes them unprefixed, which is the
    shape the clients read. Without the aliases pydantic looks for attributes named
    `email`, `name` and `type`, finds none, and every message list and message detail
    response fails validation -- `GET /api/messages` answered 500 for any non-empty
    mailbox while `GET /api/folders` cheerfully reported the counts.
    """

    email: str = Field(validation_alias="recipient_email")
    name: str | None = Field(default=None, validation_alias="recipient_name")
    type: str = Field(validation_alias="recipient_type")  # 'to', 'cc', 'bcc'

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# Resolve the forward reference used inside MessageListItem (declared
# above MessageRecipientSchema so MessageListResponse can sit between
# them cleanly).
MessageListItem.model_rebuild()


class MessageDetailResponse(BaseModel):
    """Schema for single message detail response."""

    id: int
    thread_id: int
    sender: MessageSender
    recipients: list[MessageRecipientSchema]
    subject: str
    # Snippet of the immediately preceding message in the same thread. Used by
    # the Sent view's reading-pane header to show what the user is replying to
    # instead of the (often redundant) "Re: …" subject.
    previous_message_snippet: str | None = None
    body_html: str | None
    body_text: str | None
    sent_at: datetime | None
    is_read: bool
    is_flagged: bool
    is_pinned: bool
    pinned_at: datetime | None
    has_attachments: bool
    attachments: list[AttachmentSchema] = []
    importance: str
    message_type: str = "new"  # 'new', 'reply', 'forward'
    categories: list[CategorySchema] = []
    is_draft: bool = False
    snoozed_until: datetime | None = None
    # The folder the message currently lives in. Needed by clients to gate
    # "Move to" options — moving an email to the folder it already lives in
    # is a no-op and should be disabled in the UI. URL-derived folder info
    # isn't reliable (e.g. opening a message from search), so we expose the
    # authoritative server-side value here.
    folder_id: int | None = None
    folder_slug: str | None = None

    class Config:
        from_attributes = True


# --- Search Schemas ---

class SearchResultItem(BaseModel):
    """Schema for search result item."""

    id: int
    thread_id: int
    sender: MessageSender
    recipients: list[MessageRecipientSchema]
    subject: str
    snippet: str
    is_read: bool
    is_flagged: bool
    is_pinned: bool
    pinned_at: datetime | None
    has_attachments: bool
    sent_at: datetime | None
    folder_name: str
    importance: str
    body_text: str | None
    categories: list[CategorySchema] = []
    snoozed_until: datetime | None = None

    class Config:
        from_attributes = True


class SearchResultResponse(BaseModel):
    """Schema for search results response."""

    items: list[SearchResultItem]
    total: int
    skip: int
    limit: int
    query: str


# --- Create Schemas ---

class MessageRecipientCreate(BaseModel):
    """Schema for creating a message recipient."""

    email: str
    name: str | None = None
    type: str  # 'to', 'cc', 'bcc'


class AttachmentCreate(BaseModel):
    """Schema for creating an attachment when sending a message."""

    filename: str
    content_type: str
    size_bytes: int
    file_data: str  # Base64 encoded file content
    is_inline: bool = False
    content_id: str | None = None


class MessageCreate(BaseModel):
    """Schema for creating a new message (send email)."""

    to: list[MessageRecipientCreate]
    cc: list[MessageRecipientCreate] = []
    bcc: list[MessageRecipientCreate] = []
    subject: str
    body_html: str
    body_text: str | None = None
    importance: str = "normal"
    thread_id: int | None = None  # For replies/forwards to use existing thread
    in_reply_to_id: int | None = None  # For reply chain tracking
    message_type: str = "new"  # 'new', 'reply', 'forward' - tracks if message is a reply or forward
    attachments: list[AttachmentCreate] = []  # Attachments with base64 encoded file data


class DraftCreate(BaseModel):
    """Schema for creating or updating a draft."""

    to: list[MessageRecipientCreate] = []
    cc: list[MessageRecipientCreate] = []
    bcc: list[MessageRecipientCreate] = []
    subject: str = ""
    body_html: str = ""
    body_text: str | None = None
    importance: str = "normal"
    attachments: list[AttachmentCreate] = []  # Attachments with base64 encoded file data


class DraftResponse(BaseModel):
    """Schema for draft response."""

    id: int
    subject: str
    body_html: str | None
    body_text: str | None
    to: list[MessageRecipientSchema] = []
    cc: list[MessageRecipientSchema] = []
    bcc: list[MessageRecipientSchema] = []
    importance: str
    attachments: list[AttachmentSchema] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
