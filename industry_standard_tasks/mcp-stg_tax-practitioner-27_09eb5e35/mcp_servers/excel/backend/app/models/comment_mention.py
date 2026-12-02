"""CommentMention model - @mentions in comments."""

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.comment import Comment


class CommentMention(Base):
    """
    Tracks @mentions within comments.

    Enables notifications and linking.

    entity_type values:
    - "user": @mention of a user (entity_id = user_id)
    - "cell": Reference to a cell (meta = {"cell_ref": "A1"})
    - "range": Reference to a range (meta = {"range_ref": "A1:B10"})
    - "named_range": Reference to a named range (entity_id = named_range_id)
    """

    __tablename__ = "comment_mentions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    comment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("comments.id", ondelete="CASCADE"),
        nullable=False,
    )
    entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    comment: Mapped["Comment"] = relationship("Comment", back_populates="mentions")

    __table_args__ = (
        Index("idx_comment_mentions_comment", "comment_id"),
        Index("idx_comment_mentions_entity", "entity_type", "entity_id"),
    )

    def __repr__(self) -> str:
        return f"<CommentMention(id={self.id}, type='{self.entity_type}')>"
