"""Invoice column label model."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class InvoiceColumnLabel(Base):
    """Stores custom column labels for invoice line items table."""

    __tablename__ = "invoice_column_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, default=1)
    service_date: Mapped[str] = mapped_column(String(100), nullable=False, default="Service Date")
    product_service: Mapped[str] = mapped_column(String(100), nullable=False, default="Product/service")
    sku: Mapped[str] = mapped_column(String(100), nullable=False, default="SKU")
    description: Mapped[str] = mapped_column(String(100), nullable=False, default="Description")
    qty: Mapped[str] = mapped_column(String(100), nullable=False, default="Qty")
    rate: Mapped[str] = mapped_column(String(100), nullable=False, default="Rate")
    amount: Mapped[str] = mapped_column(String(100), nullable=False, default="Amount")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
