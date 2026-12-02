"""Status-privacy model — who can see the owner's status updates.

Mirrors WhatsApp's "Status privacy" screen: one of three modes plus the
contact selections each mode operates on. Both lists are kept so toggling
between modes preserves the previous selection (matches WhatsApp behaviour).
"""

from __future__ import annotations

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StatusPrivacy(Base):
    __tablename__ = "status_privacy"

    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # "my_contacts" | "my_contacts_except" | "only_share_with"
    mode: Mapped[str] = mapped_column(String(24), default="my_contacts", nullable=False)
    # Contact ids hidden from status (used when mode == "my_contacts_except").
    excluded_contact_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    # Contact ids allowed to see status (used when mode == "only_share_with").
    included_contact_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
