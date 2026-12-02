"""Commerce models: transactions, line items, products, tax categories,
and exempt customers.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ExemptionType, TransactionType

if TYPE_CHECKING:
    from app.models.account import Address, LinkedAccount

MONEY = Numeric(14, 2)


class ProductTaxCategory(Base):
    """Bounded catalog from TaxJar's Product Category Library."""

    __tablename__ = "product_tax_category"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255))
    product_tax_code: Mapped[str] = mapped_column(String(32), index=True)
    default_taxable: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Product(Base):
    """Product categorization for tax treatment."""

    __tablename__ = "product"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255))
    external_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    linked_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("linked_account.id"), nullable=True, index=True
    )
    tax_category_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("product_tax_category.id"), nullable=True
    )
    is_exempt: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    tax_category: Mapped[Optional["ProductTaxCategory"]] = relationship(
        "ProductTaxCategory"
    )


class Transaction(Base):
    """Order or refund (discriminated by ``type``). Header-level totals."""

    __tablename__ = "transaction"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    type: Mapped[TransactionType] = mapped_column(
        Enum(TransactionType, native_enum=False, length=16), default=TransactionType.order
    )
    order_date: Mapped[date] = mapped_column(Date, index=True)
    reporting_month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM

    linked_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("linked_account.id"), nullable=True, index=True
    )
    ship_from_address_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("address.id"), nullable=True
    )
    ship_to_address_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("address.id"), nullable=True
    )
    ship_to_state: Mapped[Optional[str]] = mapped_column(String(2), nullable=True, index=True)

    provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_marketplace: Mapped[bool] = mapped_column(Boolean, default=False)

    shipping: Mapped[float] = mapped_column(MONEY, default=0)
    handling: Mapped[float] = mapped_column(MONEY, default=0)
    discount: Mapped[float] = mapped_column(MONEY, default=0)
    subtotal: Mapped[float] = mapped_column(MONEY, default=0)
    sales_tax: Mapped[float] = mapped_column(MONEY, default=0)
    total: Mapped[float] = mapped_column(MONEY, default=0)

    exemption_type: Mapped[Optional[ExemptionType]] = mapped_column(
        Enum(ExemptionType, native_enum=False, length=32), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    linked_account: Mapped[Optional["LinkedAccount"]] = relationship(
        "LinkedAccount", back_populates="transactions"
    )
    ship_from_address: Mapped[Optional["Address"]] = relationship(
        "Address", foreign_keys=[ship_from_address_id]
    )
    ship_to_address: Mapped[Optional["Address"]] = relationship(
        "Address", foreign_keys=[ship_to_address_id]
    )
    line_items: Mapped[list["TransactionLineItem"]] = relationship(
        "TransactionLineItem", back_populates="transaction"
    )


class TransactionLineItem(Base):
    """Per-product line row on a transaction."""

    __tablename__ = "transaction_line_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transaction.id"), index=True
    )
    product_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("product.id"), nullable=True
    )
    description: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(MONEY, default=0)
    amount: Mapped[float] = mapped_column(MONEY, default=0)

    transaction: Mapped["Transaction"] = relationship(
        "Transaction", back_populates="line_items"
    )
    product: Mapped[Optional["Product"]] = relationship("Product")


class ExemptCustomer(Base):
    """Customer-level exemption certificate (Pro)."""

    __tablename__ = "exempt_customer"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255))
    customer_external_id: Mapped[str] = mapped_column(String(128), index=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    exemption_type: Mapped[ExemptionType] = mapped_column(
        Enum(ExemptionType, native_enum=False, length=32)
    )
    exempt_region: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    certificate_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    expiration_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


__all__ = [
    "ProductTaxCategory",
    "Product",
    "Transaction",
    "TransactionLineItem",
    "ExemptCustomer",
]
