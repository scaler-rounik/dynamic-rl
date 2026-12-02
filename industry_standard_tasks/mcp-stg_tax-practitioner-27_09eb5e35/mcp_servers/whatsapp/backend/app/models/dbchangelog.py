"""Database changelog model for tracking database changes."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DbChangelog(Base):
    """
    Tracks database schema and data changes for auditing purposes.

    Similar to Liquibase changelog tracking, this table records all
    database modifications including migrations, seeds, and manual changes.

    Attributes:
        id: Auto-incrementing primary key.
        change_id: Unique identifier for the change (e.g., 'users_insert_001').
        author: Who made the change.
        filename: Source file that triggered the change (e.g., migration file).
        date_executed: When the change was applied.
        order_executed: Execution order within a batch.
        description: Human-readable description of the change.
        tag: Optional tag for grouping changes (e.g., 'migration', 'seed').
        checksum: Optional checksum for change verification.
        deployment_id: Optional deployment/release identifier.
        rollback_sql: Optional SQL to undo the change.
        details: JSON string with additional change details (table, operation, etc.).
        contexts: Optional execution contexts.
        labels: Optional labels for categorization.
    """

    __tablename__ = "dbchangelog"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
        index=True,
    )
    change_id: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )
    author: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    date_executed: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        index=True,
    )
    order_executed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    tag: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    deployment_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    rollback_sql: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON string
    contexts: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    labels: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    liquibase_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
