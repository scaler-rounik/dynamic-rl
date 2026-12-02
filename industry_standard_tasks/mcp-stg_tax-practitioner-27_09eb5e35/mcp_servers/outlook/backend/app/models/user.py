"""User model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.folder import Folder
    from app.models.ignored_conversation import IgnoredConversation
    from app.models.mail_compose_settings import MailComposeSettings
    from app.models.mail_junk_settings import MailJunkSettings
    from app.models.mail_message_handling import MailMessageHandling
    from app.models.mail_rule import MailRule
    from app.models.mail_settings import MailSettings
    from app.models.message import Message
    from app.models.recent_search import RecentSearch
    from app.models.signature import Signature
    from app.models.thread import Thread
    from app.models.user_settings import UserSettings


class User(Base):
    """Represents an Outlook email account holder."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    profile_picture_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Storage tracking (in bytes)
    storage_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_limit: Mapped[int] = mapped_column(
        Integer, default=16106127360, nullable=False
    )  # 15 GB default

    # Last account activity
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )

    # Relationships
    threads: Mapped[list[Thread]] = relationship(
        "Thread", back_populates="user", cascade="all, delete-orphan"
    )
    sent_messages: Mapped[list[Message]] = relationship(
        "Message", back_populates="sender", cascade="all, delete-orphan"
    )
    folders: Mapped[list[Folder]] = relationship(
        "Folder", back_populates="user", cascade="all, delete-orphan"
    )
    categories: Mapped[list[Category]] = relationship(
        "Category", back_populates="user", cascade="all, delete-orphan"
    )
    signatures: Mapped[list[Signature]] = relationship(
        "Signature", back_populates="user", cascade="all, delete-orphan"
    )
    settings: Mapped[UserSettings | None] = relationship(
        "UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    # Mail settings relationships
    mail_compose_settings: Mapped[MailComposeSettings | None] = relationship(
        "MailComposeSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    mail_junk_settings: Mapped[MailJunkSettings | None] = relationship(
        "MailJunkSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    mail_message_handling: Mapped[MailMessageHandling | None] = relationship(
        "MailMessageHandling", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    mail_settings: Mapped[MailSettings | None] = relationship(
        "MailSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    ignored_conversations: Mapped[list[IgnoredConversation]] = relationship(
        "IgnoredConversation", back_populates="user", cascade="all, delete-orphan"
    )
    mail_rules: Mapped[list[MailRule]] = relationship(
        "MailRule", back_populates="user", cascade="all, delete-orphan"
    )
    recent_searches: Mapped[list[RecentSearch]] = relationship(
        "RecentSearch", back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email='{self.email}', name='{self.name}')>"
