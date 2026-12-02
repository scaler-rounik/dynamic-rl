"""Persisted exemption edits made from the Transactions page.

Transactions are derived read-only from the seeded CSV files, so exemption
changes are stored as overrides keyed by (csv_import_id, transaction id) and
applied when the transactions list is served.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TransactionExemptionOverride(Base):
    __tablename__ = "transaction_exemption_override"
    __table_args__ = (
        UniqueConstraint(
            "csv_import_id", "transaction_external_id", name="uq_txn_exemption_override"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    csv_import_id: Mapped[int] = mapped_column(Integer, index=True)
    transaction_external_id: Mapped[str] = mapped_column(String(64), index=True)
    exemption_type: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


__all__ = ["TransactionExemptionOverride"]
