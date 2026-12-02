"""DBChangelog model for RL environment audit logging."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DBChangelog(Base):
    """Audit log table for tracking database changes.

    Response format follows the specification with nested details object
    containing operation, table, rowid, and old_values/new_values.
    """

    __tablename__ = "dbchangelog"

    # Primary identifier
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # Change metadata
    change_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(Text, nullable=True)
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Execution info
    date_executed: Mapped[str | None] = mapped_column(
        Text, server_default=text("datetime('now')"), nullable=True
    )
    order_executed: Mapped[int | None] = mapped_column(nullable=True)

    # Description and classification
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tag: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Technical metadata
    checksum: Mapped[str | None] = mapped_column(Text, nullable=True)
    deployment_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    rollback_sql: Mapped[str | None] = mapped_column(Text, nullable=True)
    liquibase_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    contexts: Mapped[str | None] = mapped_column(Text, nullable=True)
    labels: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[str | None] = mapped_column(
        Text, server_default=text("datetime('now')"), nullable=True
    )
    updated_at: Mapped[str | None] = mapped_column(
        Text, server_default=text("datetime('now')"), nullable=True
    )

    # Details fields (will be nested in API response)
    table_name: Mapped[str] = mapped_column(Text, nullable=False)
    operation: Mapped[str] = mapped_column(Text, nullable=False)
    rowid: Mapped[str | None] = mapped_column(Text, nullable=True)
    old_data: Mapped[str | None] = mapped_column(Text, nullable=True)  # old_values in API
    new_data: Mapped[str | None] = mapped_column(Text, nullable=True)  # new_values in API

    __table_args__ = (
        CheckConstraint(
            "operation IN ('INSERT', 'UPDATE', 'DELETE')", name="ck_dbchangelog_operation"
        ),
        Index("ix_dbchangelog_table_name", "table_name"),
        Index("ix_dbchangelog_date_executed", "date_executed"),
    )
