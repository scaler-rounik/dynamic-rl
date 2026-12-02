"""User preferences model for QuickBooks clone."""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class UserPreferences(Base):
    """Stores per-company UI preferences (e.g. pinned sidebar items)."""

    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("companies.id"), nullable=False, unique=True)
    pinned_ids: Mapped[str] = mapped_column(String(1000), nullable=False, default="accounting,expenses")
    #: Comma-separated app ids in the order the user dragged in Customize. Empty
    #: means "no custom order", so the app's default order applies.
    section_order: Mapped[str] = mapped_column(String(1000), nullable=False, default="")

    company: Mapped["Company"] = relationship("Company", back_populates="preferences")  # noqa: F821
