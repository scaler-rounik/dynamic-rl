"""Late fee settings model."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LateFeeSetting(Base):
    """Stores late fee configuration per company."""

    __tablename__ = "late_fee_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fee_type: Mapped[str] = mapped_column(String(20), nullable=False, default="flat")
    amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    frequency: Mapped[str] = mapped_column(String(50), nullable=False, default="Once per invoice")
    grace_period: Mapped[str] = mapped_column(String(20), nullable=False, default="None")
    apply_sales_tax: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    apply_upfront_flat_fee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
