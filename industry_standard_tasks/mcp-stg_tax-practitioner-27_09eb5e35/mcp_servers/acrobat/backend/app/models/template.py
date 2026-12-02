"""Reusable agreement templates (recipient-blank snapshots)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgreementTemplate(Base):
    """A reusable blueprint for agreements.

    Captures everything except the recipients — those are filled in when the
    template is used to spawn a new agreement. ``file_id`` is nullable so a
    deleted source file leaves the template intact (the user can pick a new
    file at use-time).
    """

    __tablename__ = "agreement_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    message: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    reminder_frequency: Mapped[str] = mapped_column(
        String(64), nullable=False, default="None", server_default="None"
    )
    file_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("uploaded_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    fields: Mapped[list["AgreementTemplateField"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="AgreementTemplateField.id",
    )


class AgreementTemplateField(Base):
    """A field placement saved on a template.

    Mirrors ``agreement_fields`` 1:1 except the recipient is identified by
    ordinal index (e.g. ``0`` = first signer at template-use time) since the
    template doesn't know which concrete signers will fill those roles yet.
    """

    __tablename__ = "agreement_template_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    template_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agreement_templates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Nullable when a field is "anyone-can-fill" or unassigned.
    recipient_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    page_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    w: Mapped[float] = mapped_column(Float, nullable=False)
    h: Mapped[float] = mapped_column(Float, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )

    template: Mapped[AgreementTemplate] = relationship(back_populates="fields")
