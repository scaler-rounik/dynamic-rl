"""Company model for QuickBooks clone."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Company(Base):
    """Represents a QuickBooks company."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ein: Mapped[str | None] = mapped_column(String(20), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    company_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Company logo held as a data URL. SQLite-only app with no object storage, so
    # the image travels inline rather than through a separate file-serving route.
    # ── Receipt intake by email (FR-027) ──────────────────────────────────
    # Local part of the forwarding address; suffixed with +expenses / +sales.
    receipt_email_prefix: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # False means only senders NOT in receipt_blocked_senders may forward.
    receipt_email_allow_everyone: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="1"
    )
    # List of email addresses barred from forwarding documents.
    receipt_blocked_senders: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, server_default="[]"
    )
    address_line1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address_line2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    country: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_address_line: Mapped[str | None] = mapped_column(String(255), nullable=True)
    public_city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    public_state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fiscal_year_start: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    accounts: Mapped[list["Account"]] = relationship(  # noqa: F821
        "Account", back_populates="company", cascade="all, delete-orphan"
    )
    customers: Mapped[list["Customer"]] = relationship(  # noqa: F821
        "Customer", back_populates="company", cascade="all, delete-orphan"
    )
    vendors: Mapped[list["Vendor"]] = relationship(  # noqa: F821
        "Vendor", back_populates="company", cascade="all, delete-orphan"
    )
    items: Mapped[list["Item"]] = relationship(  # noqa: F821
        "Item", back_populates="company", cascade="all, delete-orphan"
    )
    categories: Mapped[list["Category"]] = relationship(  # noqa: F821
        "Category", back_populates="company", cascade="all, delete-orphan"
    )
    employees: Mapped[list["Employee"]] = relationship(  # noqa: F821
        "Employee", back_populates="company", cascade="all, delete-orphan"
    )
    contractors: Mapped[list["Contractor"]] = relationship(  # noqa: F821
        "Contractor", back_populates="company", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(  # noqa: F821
        "Transaction", back_populates="company", cascade="all, delete-orphan"
    )
    bookmarks: Mapped[list["Bookmark"]] = relationship(  # noqa: F821
        "Bookmark", back_populates="company", cascade="all, delete-orphan"
    )
    preferences: Mapped["UserPreferences | None"] = relationship(  # noqa: F821
        "UserPreferences", back_populates="company", uselist=False, cascade="all, delete-orphan"
    )
