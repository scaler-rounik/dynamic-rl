"""BankRoutingNumber model — maps ABA routing numbers to bank names."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BankRoutingNumber(Base):
    """Stores known ABA routing numbers and their associated bank info."""

    __tablename__ = "bank_routing_numbers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    routing_number: Mapped[str] = mapped_column(
        String(9), nullable=False, unique=True, index=True
    )
    bank_name: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
