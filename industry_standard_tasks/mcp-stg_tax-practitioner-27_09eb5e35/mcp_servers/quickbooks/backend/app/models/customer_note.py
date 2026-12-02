"""Customer note and comment models."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class CustomerNote(Base):
    """A note attached to a customer."""

    __tablename__ = "customer_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    author: Mapped[str] = mapped_column(String(100), nullable=False, default="Qbo_user")
    starred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    comments: Mapped[list["CustomerNoteComment"]] = relationship(
        "CustomerNoteComment", back_populates="note", cascade="all, delete-orphan",
        order_by="CustomerNoteComment.created_at"
    )


class CustomerNoteComment(Base):
    """A comment on a customer note."""

    __tablename__ = "customer_note_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    note_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customer_notes.id"), nullable=False
    )
    author: Mapped[str] = mapped_column(String(100), nullable=False, default="Qbo_user")
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    note: Mapped["CustomerNote"] = relationship("CustomerNote", back_populates="comments")
