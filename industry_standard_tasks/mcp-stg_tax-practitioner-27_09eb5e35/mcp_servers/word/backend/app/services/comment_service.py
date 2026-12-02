"""Comment service for managing comment operations."""

from __future__ import annotations

import re
from typing import Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.comment import Comment
from app.models.comment_mention import CommentMention
from app.models.document import Document
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentUpdate

# Regex pattern to match @[user:ID] mentions in content
MENTION_PATTERN = re.compile(r"@\[user:(\d+)\]")


def _hydrate_content_mentions(content: str | None, users_dict: dict[int, User]) -> str | None:
    """
    Replace @[user:ID] placeholders in content with actual user names.

    Args:
        content: The comment content with @[user:ID] placeholders
        users_dict: Dictionary mapping user IDs to User objects

    Returns:
        Content with placeholders replaced by user names
    """
    if not content:
        return content

    def replace_mention(match: re.Match) -> str:
        user_id = int(match.group(1))
        user = users_dict.get(user_id)
        if user:
            display_name = user.name or user.email
            return f"@{display_name}"
        return "@Unknown User"

    return MENTION_PATTERN.sub(replace_mention, content)


def _load_mention_users(db: Session, comments: list[Comment]) -> None:
    """
    Load user details for all mentions in the given comments and hydrate content.

    This function:
    1. Fetches user data for all mentioned users
    2. Attaches users to mention objects for serialization
    3. Hydrates @[user:ID] placeholders in content with actual names
    """
    # Collect all unique user IDs from mentions AND content patterns
    user_ids = set()

    for comment in comments:
        # From mention records
        if hasattr(comment, "mentions") and comment.mentions:
            for mention in comment.mentions:
                if mention.entity_type == "user" and mention.entity_id:
                    user_ids.add(mention.entity_id)

        # From content patterns @[user:ID]
        if comment.content:
            for match in MENTION_PATTERN.finditer(comment.content):
                user_ids.add(int(match.group(1)))

        # Also get the comment author
        if comment.user_id:
            user_ids.add(comment.user_id)

    if not user_ids:
        return

    # Fetch all users in one query
    stmt = select(User).where(User.id.in_(user_ids))
    result = db.execute(stmt)
    users_dict = {user.id: user for user in result.scalars().all()}

    # Process each comment
    for comment in comments:
        # Attach users to mentions
        if hasattr(comment, "mentions") and comment.mentions:
            for mention in comment.mentions:
                if mention.entity_type == "user" and mention.entity_id:
                    mention._user_cache = users_dict.get(mention.entity_id)

        # Hydrate content - replace @[user:ID] with actual names
        if comment.content:
            comment.content = _hydrate_content_mentions(comment.content, users_dict)


def get_comment_by_id(
    db: Session, comment_id: int, include_replies: bool = False
) -> Optional[Comment]:
    """Get a comment by ID with mentions and user details."""
    stmt = select(Comment).where(Comment.id == comment_id)
    stmt = stmt.options(joinedload(Comment.mentions))  # Eager load mentions

    if include_replies:
        stmt = stmt.options(joinedload(Comment.replies))

    result = db.execute(stmt)
    comment = result.unique().scalar_one_or_none()

    if comment:
        # Load user details for mentions
        _load_mention_users(db, [comment])

    return comment


def get_comments_by_document(
    db: Session, document_id: int, include_resolved: bool = False, skip: int = 0, limit: int = 100
) -> tuple[list[Comment], int]:
    """Get all comments for a document including replies, with mentions and user details."""
    stmt = select(Comment).where(Comment.document_id == document_id)
    stmt = stmt.options(joinedload(Comment.mentions))  # Eager load mentions

    count_stmt = select(func.count()).select_from(Comment).where(Comment.document_id == document_id)

    if not include_resolved:
        # For resolved filter, we check parent comments. Replies inherit resolved status from parent.
        # Get IDs of unresolved parent comments
        unresolved_parent_ids = select(Comment.id).where(
            Comment.document_id == document_id,
            Comment.parent_comment_id.is_(None),
            Comment.is_resolved.is_(False),
        )
        # Include: parent comments that are not resolved, OR replies to unresolved parents
        stmt = stmt.where(
            or_(
                and_(Comment.parent_comment_id.is_(None), Comment.is_resolved.is_(False)),
                Comment.parent_comment_id.in_(unresolved_parent_ids),
            )
        )
        count_stmt = count_stmt.where(
            or_(
                and_(Comment.parent_comment_id.is_(None), Comment.is_resolved.is_(False)),
                Comment.parent_comment_id.in_(unresolved_parent_ids),
            )
        )

    total = db.execute(count_stmt).scalar() or 0

    # Order by created_at so parent comments come before their replies
    stmt = stmt.order_by(Comment.created_at.asc()).offset(skip).limit(limit)
    result = db.execute(stmt)
    comments = list(result.unique().scalars().all())

    # Load user details for all mentions
    _load_mention_users(db, comments)

    return comments, total


def get_comments_by_block(
    db: Session, block_id: int, include_resolved: bool = False
) -> list[Comment]:
    """Get comments for a specific block with mentions and user details."""
    stmt = select(Comment).where(Comment.block_id == block_id)
    stmt = stmt.options(joinedload(Comment.mentions))  # Eager load mentions

    if not include_resolved:
        stmt = stmt.where(Comment.is_resolved.is_(False))

    stmt = stmt.order_by(Comment.created_at.desc())
    result = db.execute(stmt)
    comments = list(result.unique().scalars().all())

    # Load user details for all mentions
    _load_mention_users(db, comments)

    return comments


def get_comments_by_user(
    db: Session, user_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[Comment], int]:
    """Get comments created by a user with mentions and user details."""
    count_stmt = select(func.count()).select_from(Comment).where(Comment.user_id == user_id)
    total = db.execute(count_stmt).scalar() or 0

    stmt = select(Comment).where(Comment.user_id == user_id)
    stmt = stmt.options(joinedload(Comment.mentions))  # Eager load mentions
    stmt = stmt.order_by(Comment.created_at.desc()).offset(skip).limit(limit)
    result = db.execute(stmt)
    comments = list(result.unique().scalars().all())

    # Load user details for all mentions
    _load_mention_users(db, comments)

    return comments, total


def create_comment(db: Session, comment_data: CommentCreate) -> Comment:
    """Create a new comment with mentions."""
    # Extract mentioned_user_ids before creating comment
    comment_dict = comment_data.model_dump()
    mentioned_user_ids = comment_dict.pop("mentioned_user_ids", [])

    # Create the comment
    comment = Comment(**comment_dict)
    db.add(comment)
    db.flush()  # Flush to get comment.id without committing

    # Create mention records for each mentioned user
    if mentioned_user_ids:
        for user_id in mentioned_user_ids:
            mention = CommentMention(comment_id=comment.id, entity_type="user", entity_id=user_id)
            db.add(mention)

    db.commit()
    db.refresh(comment)
    return comment


def update_comment(db: Session, comment_id: int, comment_data: CommentUpdate) -> Optional[Comment]:
    """Update a comment."""
    comment = get_comment_by_id(db, comment_id)
    if not comment:
        return None

    update_dict = comment_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(comment, field, value)

    db.commit()
    db.refresh(comment)
    return comment


def resolve_comment(db: Session, comment_id: int) -> Optional[Comment]:
    """Resolve a comment and all its replies."""
    comment = get_comment_by_id(db, comment_id, include_replies=True)
    if not comment:
        return None

    comment.is_resolved = True

    # Resolve all replies as well
    if comment.replies:
        for reply in comment.replies:
            reply.is_resolved = True

    db.commit()
    db.refresh(comment)
    return comment


def unresolve_comment(db: Session, comment_id: int) -> Optional[Comment]:
    """Unresolve a comment."""
    comment = get_comment_by_id(db, comment_id)
    if not comment:
        return None

    comment.is_resolved = False
    db.commit()
    db.refresh(comment)
    return comment


def delete_comment(db: Session, comment_id: int) -> bool:
    """Delete a comment and its replies.

    For parent comments, this will cascade delete all replies.
    For replies, only the specific reply is deleted (not the parent).
    """
    comment = get_comment_by_id(db, comment_id, include_replies=True)
    if not comment:
        return False

    # If this is a parent comment (has no parent), delete all its replies first
    # This handles cascade manually since SQLite foreign keys may not be enabled
    if comment.parent_comment_id is None and comment.replies:
        for reply in comment.replies:
            db.delete(reply)

    db.delete(comment)
    db.commit()
    return True


def add_comment_mention(
    db: Session, comment_id: int, entity_type: str, entity_id: int, meta: Optional[str] = None
) -> CommentMention:
    """Add a mention to a comment."""
    mention = CommentMention(
        comment_id=comment_id, entity_type=entity_type, entity_id=entity_id, meta=meta
    )
    db.add(mention)
    db.commit()
    db.refresh(mention)
    return mention


def get_comments_mentioning_user(
    db: Session, user_id: int, skip: int = 0, limit: int = 100
) -> tuple[list[Comment], int]:
    """Get all comments where a specific user is mentioned with user details."""
    # Join Comment with CommentMention to find mentions
    stmt = (
        select(Comment)
        .join(CommentMention, Comment.id == CommentMention.comment_id)
        .options(joinedload(Comment.mentions))  # Eager load mentions
        .where(CommentMention.entity_type == "user")
        .where(CommentMention.entity_id == user_id)
        .order_by(Comment.created_at.desc())
    )

    count_stmt = (
        select(func.count())
        .select_from(Comment)
        .join(CommentMention, Comment.id == CommentMention.comment_id)
        .where(CommentMention.entity_type == "user")
        .where(CommentMention.entity_id == user_id)
    )

    total = db.execute(count_stmt).scalar() or 0

    stmt = stmt.offset(skip).limit(limit)
    result = db.execute(stmt)
    comments = list(result.unique().scalars().all())

    # Load user details for all mentions
    _load_mention_users(db, comments)

    return comments, total


def get_comments_by_document_name(
    db: Session,
    document_name: str,
    owner_id: Optional[int] = None,
    include_resolved: bool = False,
) -> dict[int, tuple[list[Comment], int]]:
    """Get all comments for documents with a specific name.

    Since document names are not unique, this returns comments grouped by document ID.

    Args:
        db: Database session
        document_name: The title/name of the document to search for
        owner_id: Optional filter by document owner ID
        include_resolved: Whether to include resolved comments

    Returns:
        Dictionary mapping document_id to (comments_list, total_count) tuple
    """
    # First, find all documents with the given name
    doc_stmt = select(Document).where(Document.title == document_name)
    doc_stmt = doc_stmt.where(Document.is_deleted.is_(False))

    if owner_id is not None:
        doc_stmt = doc_stmt.where(Document.owner_id == owner_id)

    doc_result = db.execute(doc_stmt)
    documents = list(doc_result.scalars().all())

    if not documents:
        return {}

    # Get document IDs
    document_ids = [doc.id for doc in documents]

    # Build query for comments from these documents
    stmt = (
        select(Comment)
        .where(Comment.document_id.in_(document_ids))
        .options(joinedload(Comment.mentions))
    )

    if not include_resolved:
        # Get IDs of unresolved parent comments
        unresolved_parent_ids = select(Comment.id).where(
            Comment.document_id.in_(document_ids),
            Comment.parent_comment_id.is_(None),
            Comment.is_resolved.is_(False),
        )
        # Include: parent comments that are not resolved, OR replies to unresolved parents
        stmt = stmt.where(
            or_(
                and_(Comment.parent_comment_id.is_(None), Comment.is_resolved.is_(False)),
                Comment.parent_comment_id.in_(unresolved_parent_ids),
            )
        )

    stmt = stmt.order_by(Comment.created_at.asc())
    result = db.execute(stmt)
    all_comments = list(result.unique().scalars().all())

    # Load user details for all mentions
    _load_mention_users(db, all_comments)

    # Group comments by document_id
    comments_by_doc: dict[int, list[Comment]] = {}
    for comment in all_comments:
        if comment.document_id not in comments_by_doc:
            comments_by_doc[comment.document_id] = []
        comments_by_doc[comment.document_id].append(comment)

    # Create result with counts
    result_dict = {}
    for doc_id, comments_list in comments_by_doc.items():
        result_dict[doc_id] = (comments_list, len(comments_list))

    # Add documents with no comments
    for doc in documents:
        if doc.id not in result_dict:
            result_dict[doc.id] = ([], 0)

    return result_dict
