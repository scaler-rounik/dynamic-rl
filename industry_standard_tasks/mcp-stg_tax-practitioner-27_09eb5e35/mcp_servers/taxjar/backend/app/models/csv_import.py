"""Spreadsheet (CSV) import model.

Each row mirrors one entry in TaxJar's "Spreadsheet Imports" list: a single
uploaded spreadsheet, the number of transactions it imported, how many rows
failed, when it was created, and its processing status.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import CsvImportStatus


class CsvImport(Base):
    """A single spreadsheet import job shown in the Spreadsheet Imports table."""

    __tablename__ = "csv_import"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), index=True)
    # Nullable: a fully-failed import reports "-" (no count) rather than 0.
    imported_transactions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failed_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[CsvImportStatus] = mapped_column(
        Enum(CsvImportStatus, native_enum=False, length=16),
        default=CsvImportStatus.completed,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, index=True
    )


__all__ = ["CsvImport"]
