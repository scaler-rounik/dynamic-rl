"""Number counter model — atomic sequence counters per company/entity type."""

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NumberCounter(Base):
    """Maintains the last-used number for entity types (e.g. credit memos)."""

    __tablename__ = "number_counters"
    __table_args__ = (
        UniqueConstraint(
            "company_id", "entity_type", name="uq_number_counters_company_entity"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=1000)
