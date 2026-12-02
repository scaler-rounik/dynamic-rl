"""Business Tax settings — the company's chosen filing entity (FR-084)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BusinessTaxSettings(Base):
    """One row per company holding the selected business entity.

    Until an entity is chosen the Business Tax overview shows its
    "Select your business type" prompts, which is how the reference behaves.
    """

    __tablename__ = "business_tax_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False, unique=True
    )
    #: One of app.api.business_tax.ENTITY_TYPES, or NULL when not yet chosen.
    business_entity: Mapped[str | None] = mapped_column(String(60), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
