"""UserWorkbookPreference model - per-user workbook settings."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workbook import Workbook


class UserWorkbookPreference(Base):
    """
    Per-user, per-workbook preferences.

    Stored separately so each user can have their own view settings.

    preferences JSON structure:
    {
        "zoom": 100,
        "activeSheetId": "uuid-here",
        "selectedCell": "A1",
        "scrollPosition": {"row": 0, "col": 0},
        "sidebarCollapsed": false,
        "gridlinesVisible": true
    }
    """

    __tablename__ = "user_workbook_preferences"

    # Composite primary key
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        primary_key=True,
    )

    preferences: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamp
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    user: Mapped["User"] = relationship("User")
    workbook: Mapped["Workbook"] = relationship("Workbook")

    def __repr__(self) -> str:
        return f"<UserWorkbookPreference(user={self.user_id}, workbook='{self.workbook_id}')>"
