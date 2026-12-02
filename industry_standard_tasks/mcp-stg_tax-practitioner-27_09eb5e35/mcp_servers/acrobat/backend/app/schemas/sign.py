"""Pydantic schemas for the public recipient sign-portal API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas._base import UtcModel
from app.schemas.agreements import AgreementStatus, RecipientRole, RecipientStatus


SignViewState = Literal["pending", "signed", "declined"]


class SignViewRecipient(BaseModel):
    """Public-facing recipient row.

    Intentionally drops anything sender-only (e.g. the sign token of *other*
    recipients) — only the recipient on this token sees their own status
    and identity, and peers are listed name + email + status.
    """

    id: int
    email: str
    name: str
    status: RecipientStatus
    role: RecipientRole = "signer"
    position: int


class SignViewField(BaseModel):
    """A placed field as seen by the recipient.

    Includes the existing submission (if any) so a recipient who reloads
    after partial entry — e.g. switched devices — sees their own values
    re-populated.
    """

    id: int
    recipient_id: int | None
    type: str
    label: str
    page_index: int
    x: float
    y: float
    w: float
    h: float
    required: bool
    submitted_value: str | None = None


class SignViewSchema(UtcModel):
    """Body returned by `GET /api/sign/{token}`."""

    agreement_id: str
    agreement_name: str
    subject: str
    message: str
    sender_name: str
    sender_email: str
    file_id: str | None
    file_name: str | None
    agreement_status: AgreementStatus
    state: SignViewState
    expires_at: datetime | None
    used_at: datetime | None
    recipient: SignViewRecipient
    other_recipients: list[SignViewRecipient]
    fields: list[SignViewField]


class FieldSubmissionInput(BaseModel):
    """One field's submitted value for `POST /sign/{token}/complete`."""

    field_id: int
    # Free-form by design: text answers, ISO date strings, "true"/"false"
    # for checkboxes, or base64 data URLs for signature/initials/image
    # fields. Capped to keep a malformed payload from blowing up the row
    # (~5MB raw JSON would still encode to a tens-of-KB sig PNG).
    value: str = Field(default="", max_length=10_000_000)


class SignCompleteRequest(BaseModel):
    """Request body for `POST /sign/{token}/complete`."""

    submissions: list[FieldSubmissionInput] = Field(default_factory=list, max_length=100)
    # End-of-document signature captured when the agreement had no positioned
    # signature fields. Persisted on the recipient row so the completed
    # agreement renders an end-of-doc SignatureBlock in the viewer.
    signature_value: str | None = Field(default=None, max_length=10_000_000)


class SignDeclineRequest(BaseModel):
    """Request body for `POST /sign/{token}/decline`."""

    reason: str = Field(default="", max_length=500)
