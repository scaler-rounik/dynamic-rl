"""Pydantic schemas for the agreements API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas._base import UtcModel

# Status values that flow over the wire. The DB column is a free-form string,
# but only these values are valid in the API.
AgreementStatus = Literal[
    "draft",
    "in_progress",
    "completed",
    "canceled",
    "declined",
    "expired",
]

RecipientStatus = Literal[
    "pending",
    "signed",
    "declined",
    "bounced",
]

RecipientRole = Literal["signer", "approver"]

ActivityType = Literal[
    "created",
    "sent",
    "bounced",
    "cancelled",
    "signed",
    "completed",
    "declined",
]


_EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RecipientCreate(BaseModel):
    """Request body for one signer when creating an agreement."""

    email: str = Field(..., pattern=_EMAIL_RE, max_length=255)
    # Length matches `agreement_recipients.name` in the migration so the
    # API rejects oversized values with 422 before they hit the DB.
    name: str = Field(default="", max_length=255)
    # Optional role; defaults to "signer" so legacy clients (and any caller
    # who doesn't care about approvers) keep working unchanged.
    role: RecipientRole = "signer"

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class FieldCreate(BaseModel):
    """One placed field at agreement-create time.

    Coordinates are 0..1 of the page so they survive zoom changes and
    differing recipient viewports. ``recipient_index`` references the
    position of a signer in the same request's ``recipients`` array; the
    service resolves it to the persisted ``agreement_recipients.id``.
    """

    type: str = Field(..., max_length=64)
    label: str = Field(default="", max_length=255)
    # `None` means "any signer / unassigned". Indexes outside the recipients
    # array are rejected with 422 by the service.
    recipient_index: int | None = Field(default=None, ge=0)
    page_index: int = Field(default=1, ge=1)
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    w: float = Field(..., gt=0.0, le=1.0)
    h: float = Field(..., gt=0.0, le=1.0)
    required: bool = False
    # Sender-authored pre-fill / inline value. Empty string and None are
    # both treated as "no value" by the viewer.
    value: str | None = Field(default=None)


class AgreementCreate(BaseModel):
    """Request body for `POST /agreements`."""

    file_id: str = Field(..., description="ID of the previously uploaded file.")
    recipients: list[RecipientCreate] = Field(..., min_length=1)
    message: str = ""
    # Optional override for the agreement display name. When omitted (or blank),
    # the service falls back to the uploaded file's name.
    name: str | None = Field(default=None, max_length=512)
    # Email subject line shown to recipients. Captured in Step 3's "Subject"
    # field; persisted as-is so the tracking surface can replay it.
    subject: str = ""
    # Display label from the Step 3 reminder dropdown ("None", "Every day",
    # "Every business day", "Every two days", "Every week"). Stored verbatim;
    # the value is currently a no-op (no scheduler), but persisting unblocks
    # the FE and lets a future job runner read frequency from one place.
    reminder_frequency: str = Field(default="None", max_length=64)
    # Field placements authored in the prepare flow. Empty when the sender
    # used the auto-add path (one e-signature per recipient is still sent
    # via this list — the FE inserts them before submitting).
    fields: list[FieldCreate] = Field(default_factory=list)
    # When true, the service also persists a sibling template snapshot from
    # this agreement's metadata + fields. Recipients are intentionally NOT
    # carried into the template (templates are blueprints — recipients are
    # filled in each time the template is reused).
    save_as_template: bool = False
    # Optional override for the spawned template's name. Falls back to the
    # agreement's `name` when omitted/blank.
    template_name: str | None = Field(default=None, max_length=512)


class DraftCreate(BaseModel):
    """Request body for `POST /agreements/draft` — saves a partial flow as draft."""

    file_id: str | None = Field(default=None, description="ID of the uploaded file, if already chosen.")
    recipients: list[RecipientCreate] = Field(default_factory=list)
    name: str | None = Field(default=None, max_length=512)
    subject: str = ""
    message: str = ""
    reminder_frequency: str = Field(default="None", max_length=64)
    fields: list[FieldCreate] = Field(default_factory=list)


class DraftUpdate(BaseModel):
    """Request body for `PUT /agreements/{id}` — partial update of a draft."""

    file_id: str | None = None
    recipients: list[RecipientCreate] | None = None
    name: str | None = Field(default=None, max_length=512)
    subject: str | None = None
    message: str | None = None
    reminder_frequency: str | None = None
    fields: list[FieldCreate] | None = None


class FieldValueUpdate(BaseModel):
    """Request body for `PATCH /agreements/{id}/fields/{field_id}`.

    Used by the viewer's fill layer to persist a single field's typed
    value without rewriting the whole draft payload.
    """

    value: str | None = None


class AgreementCancel(BaseModel):
    """Request body for `POST /agreements/{id}/cancel`."""

    reason: str = ""


class ReminderSend(BaseModel):
    """Request body for `POST /agreements/{id}/remind`."""

    note: str = Field(default="", max_length=2000)


class RecipientSchema(UtcModel):
    id: int
    email: str
    name: str
    status: RecipientStatus
    role: RecipientRole = "signer"
    position: int
    signed_at: datetime | None = None
    bounced_at: datetime | None = None
    # Public sign-portal token. Surfaced on AgreementDetail (sender-only
    # scope) so the sender can copy-paste the URL until email delivery is
    # implemented. Null when the token row is missing for any reason.
    sign_token: str | None = None
    # End-of-document signature value — captured when the recipient signed
    # an agreement that had no positioned signature fields. Populated after
    # the recipient submits via the sign portal.
    signature_value: str | None = None


class ActivitySchema(UtcModel):
    id: int
    type: ActivityType
    actor_name: str
    actor_email: str
    target_email: str
    message: str
    created_at: datetime


class FieldSchema(BaseModel):
    """Persisted field placement returned with an agreement detail."""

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
    value: str | None = None
    # Most recent recipient submission value — populated for completed/signed
    # agreements so the viewer can render the signed overlay without a
    # separate endpoint.
    submitted_value: str | None = None


class AgreementSummary(UtcModel):
    """Row in the All-agreements list."""

    id: str
    name: str
    sent_at: datetime
    sender_id: str
    sender_name: str
    sender_email: str
    status: AgreementStatus
    # Aggregate counts to render "0 of 1 completed" without extra fetches.
    completed_count: int
    total_count: int
    # True when the sender is also one of the pending recipients — surfaces
    # in the "Waiting for you" bucket so the user knows they need to sign.
    is_waiting_for_you: bool = False


class AgreementListResponse(BaseModel):
    agreements: list[AgreementSummary]


class AgreementDetail(AgreementSummary):
    """Full record returned by GET/POST/{id}."""

    file_id: str | None
    subject: str
    message: str
    reminder_frequency: str
    recipients: list[RecipientSchema]
    activity: list[ActivitySchema]
    fields: list[FieldSchema]
    cancelled_at: datetime | None = None
    completed_at: datetime | None = None
