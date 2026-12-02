"""Agreements (e-signature requests) and their recipients/activity log."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Agreement(Base):
    """An e-signature request the user sent (or received).

    Status values mirror the labels Acrobat shows in the All-agreements list:
        - ``in_progress``       — sent, waiting for recipients
        - ``completed``         — all recipients signed
        - ``canceled``          — sender cancelled (label: "Canceled/Declined")
        - ``declined``          — recipient declined (label: "Canceled/Declined")
    """

    __tablename__ = "agreements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("uploaded_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    sender_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=False
    )
    sender_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sender_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Display label shown in the Step 3 dropdown ("None", "Every day", etc).
    # Persisted verbatim so the no-op scheduler / future job runner can map
    # labels → schedules in one place. Defaults to "None" — no reminders.
    reminder_frequency: Mapped[str] = mapped_column(
        String(64), nullable=False, default="None", server_default="None"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="in_progress")

    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=_utcnow, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    recipients: Mapped[list["AgreementRecipient"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="AgreementRecipient.position",
    )
    activity: Mapped[list["AgreementActivity"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="AgreementActivity.created_at.desc()",
    )
    fields: Mapped[list["AgreementField"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="AgreementField.id",
    )


class AgreementRecipient(Base):
    """One signer on an agreement."""

    __tablename__ = "agreement_recipients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # Per-recipient signing state. Mirrors the agreement-wide status but
    # lives on the row so the UI can show "0 of N completed".
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    # "signer" — must sign (default, preserves pre-role behavior).
    # "approver" — reviews/approves; no signature requirement, no signature
    # field is placed for them, SigningView skips the signature block.
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="signer")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    bounced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    # Captured when the recipient signs an agreement that had no positioned
    # signature fields — the SigningView shows an end-of-document SignatureBlock
    # in that case, and the value (typed name or base64 PNG) is stored here so
    # the viewer can re-render the same block on the completed agreement.
    signature_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    agreement: Mapped[Agreement] = relationship(back_populates="recipients")
    sign_token: Mapped["RecipientSignToken | None"] = relationship(
        back_populates="recipient",
        cascade="all, delete-orphan",
        uselist=False,
    )
    submissions: Mapped[list["AgreementFieldSubmission"]] = relationship(
        back_populates="recipient",
        cascade="all, delete-orphan",
        order_by="AgreementFieldSubmission.id",
    )


class AgreementActivity(Base):
    """A single entry in an agreement's audit/activity log."""

    __tablename__ = "agreement_activity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Stable machine-readable type so the frontend can re-render display text
    # in any locale. Examples: created, sent, bounced, cancelled, signed, completed.
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    target_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=_utcnow, nullable=False)

    agreement: Mapped[Agreement] = relationship(back_populates="activity")


class AgreementField(Base):
    """A field placed on the document during the prepare-to-send flow.

    Coordinates are normalized to 0..1 of the page so the same row can render
    correctly across viewer zoom levels and recipient devices. ``page_index``
    is 1-based to match pdfjs's page numbering.
    """

    __tablename__ = "agreement_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agreement_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agreements.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Nullable so a field can be authored before being assigned to a signer.
    # Today every field carries a recipient; the column is permissive so future
    # "anyone-can-fill" placements (e.g. CC review markup) don't need a schema bump.
    recipient_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("agreement_recipients.id", ondelete="SET NULL"),
        nullable=True,
    )
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    page_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    w: Mapped[float] = mapped_column(Float, nullable=False)
    h: Mapped[float] = mapped_column(Float, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Sender-side pre-fill / inline value. The viewer's fill-layer reads
    # this to hydrate the typed text/date/number into a placed field after
    # a draft is saved. Recipient-side answers continue to live on
    # AgreementFieldSubmission so the audit trail stays separate.
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )

    agreement: Mapped[Agreement] = relationship(back_populates="fields")
    submissions: Mapped[list["AgreementFieldSubmission"]] = relationship(
        back_populates="field",
        cascade="all, delete-orphan",
        order_by="AgreementFieldSubmission.id",
    )


class RecipientSignToken(Base):
    """Public token used by a recipient to view and act on their agreement.

    Stored in its own table (rather than as a column on ``agreement_recipients``)
    so token rotation, expiry sweeps, and a future "revoke and reissue" flow
    can be added without rewriting the recipient row. Today the relationship
    is 1:1 enforced by the unique index on ``recipient_id``.
    """

    __tablename__ = "recipient_sign_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("agreement_recipients.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    token: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )
    # Set when the recipient submits a sign or decline action. Acts as the
    # idempotency marker — a token whose ``used_at`` is set rejects subsequent
    # write attempts so a double-click doesn't double-emit activity events.
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )

    recipient: Mapped[AgreementRecipient] = relationship(back_populates="sign_token")


class AgreementFieldSubmission(Base):
    """A recipient's value for one placed field.

    ``value`` is text for typed/date/checkbox fields and a base64 data URL
    for signature/initials/image fields. Stored as TEXT so a 50-100 KB
    signature PNG fits without a separate blob store.
    """

    __tablename__ = "agreement_field_submissions"
    __table_args__ = (
        UniqueConstraint(
            "field_id",
            "recipient_id",
            name="uq_agreement_field_submissions_field_id_recipient_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    field_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("agreement_fields.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("agreement_recipients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    value: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )

    field: Mapped[AgreementField] = relationship(back_populates="submissions")
    recipient: Mapped[AgreementRecipient] = relationship(back_populates="submissions")
