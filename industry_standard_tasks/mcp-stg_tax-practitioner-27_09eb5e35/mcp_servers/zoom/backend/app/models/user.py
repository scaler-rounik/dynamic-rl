"""User account, linked accounts, licenses, and login sessions."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    first_name: Mapped[str | None] = mapped_column(String(255))
    last_name: Mapped[str | None] = mapped_column(String(255))
    avatar_url: Mapped[str | None] = mapped_column(String(1024))
    avatar_initials_color: Mapped[str | None] = mapped_column(String(16))
    phone: Mapped[str | None] = mapped_column(String(64))
    phone_country_code: Mapped[str | None] = mapped_column(String(8))
    phone_label: Mapped[str | None] = mapped_column(String(32))
    department: Mapped[str | None] = mapped_column(String(255))
    job_title: Mapped[str | None] = mapped_column(String(255))
    location: Mapped[str | None] = mapped_column(String(255))
    company: Mapped[str | None] = mapped_column(String(255))
    name_pronunciation: Mapped[str | None] = mapped_column(String(255))
    manager: Mapped[str | None] = mapped_column(String(255))
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    time_zone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Calcutta")
    date_format: Mapped[str] = mapped_column(String(32), nullable=False, default="mm/dd/yyyy")
    time_format: Mapped[str] = mapped_column(String(8), nullable=False, default="12h")
    plan_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="workplace_basic"
    )
    plan_label: Mapped[str | None] = mapped_column(String(64))
    pmi: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    pmi_passcode: Mapped[str | None] = mapped_column(String(32))
    pmi_use_for_instant: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    host_key: Mapped[str | None] = mapped_column(String(16))
    sign_in_email: Mapped[str | None] = mapped_column(String(255))
    zmail: Mapped[str | None] = mapped_column(String(255))
    is_account_owner: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)


class UserLinkedAccount(Base):
    __tablename__ = "user_linked_accounts"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_user_linked_provider"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class UserLicense(Base):
    __tablename__ = "user_licenses"
    __table_args__ = (UniqueConstraint("user_id", "product", name="uq_user_license_product"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    capacity: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_name: Mapped[str | None] = mapped_column(String(128))
    device_version: Mapped[str | None] = mapped_column(String(64))
    os: Mapped[str | None] = mapped_column(String(64))
    last_login_location: Mapped[str | None] = mapped_column(String(255))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
    is_current: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
