"""Messages API endpoints."""

from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user_id, get_db
from app.models.category import Category
from app.models.folder import Folder
from app.models.message import Message
from app.models.message_category import MessageCategory
from app.models.message_recipient import MessageRecipient
from app.models.user import User

from app.schemas.message import (
    MessageCreate,
    MessageDetailResponse,
    MessageListItem,
    MessageListResponse,
    MessageRecipientSchema,
    MessageSender,
    SearchResultItem,
    SearchResultResponse,
)

router = APIRouter(prefix="/messages", tags=["messages"])


def build_message_detail_response(
    message: Message,
    previous_message_snippet: str | None = None,
) -> MessageDetailResponse:
    """Helper function to build MessageDetailResponse from a Message object."""
    from app.models.message_category import MessageCategory
    from app.schemas.message import AttachmentSchema, CategorySchema

    sender = message.sender
    recipients = [
        MessageRecipientSchema(
            email=r.recipient_email,
            name=r.recipient_name,
            type=r.recipient_type,
        )
        for r in message.recipients
    ]

    # Build attachments with download URLs
    attachments = [
        AttachmentSchema(
            id=att.id,
            filename=att.filename,
            content_type=att.content_type,
            size_bytes=att.size_bytes,
            is_inline=att.is_inline,
            download_url=f"/api/attachments/{att.id}/download",
        )
        for att in message.attachments
        if not att.is_inline
    ]

    categories = [
        CategorySchema(
            id=msg_cat.category.id,
            name=msg_cat.category.name,
            color=msg_cat.category.color,
        )
        for msg_cat in message.categories
    ]

    return MessageDetailResponse(
        id=message.id,
        thread_id=message.thread_id,
        sender=MessageSender(
            id=sender.id,
            name=sender.name,
            email=sender.email,
            profile_picture_url=sender.profile_picture_url,
        ),
        recipients=recipients,
        subject=message.subject,
        previous_message_snippet=previous_message_snippet,
        body_html=message.body_html,
        body_text=message.body_text,
        sent_at=message.sent_at,
        is_read=message.is_read,
        is_flagged=message.is_flagged,
        is_pinned=message.is_pinned,
        pinned_at=message.pinned_at,
        has_attachments=message.has_attachments,
        attachments=attachments,
        importance=message.importance,
        message_type=message.message_type,
        categories=categories,
        is_draft=message.is_draft,
        snoozed_until=message.snoozed_until,
        folder_id=message.folder_id,
        folder_slug=message.folder.slug if message.folder else None,
    )


@router.get("/search", response_model=SearchResultResponse)
def search_messages(
    q: str | None = Query(default=None, description="Search query"),
    sender_q: str | None = Query(default=None, description="Substring match on sender name/email (used by the People tab)"),
    folder_id: int | None = Query(default=None, description="Filter by folder ID"),
    subject: str | None = Query(default=None, description="Filter by subject"),
    from_email: str | None = Query(default=None, alias="from", description="Filter by sender email(s), comma-separated"),
    to_email: str | None = Query(default=None, alias="to", description="Filter by recipient email(s), comma-separated"),
    cc_email: str | None = Query(default=None, alias="cc", description="Filter by CC email(s), comma-separated"),
    category_id: int | None = Query(default=None, description="Filter by category ID"),
    date_from: str | None = Query(default=None, description="Filter messages from this date (YYYY-MM-DD)"),
    date_to: str | None = Query(default=None, description="Filter messages until this date (YYYY-MM-DD)"),
    is_read: bool | None = Query(default=None, description="Filter by read status"),
    has_attachments: bool | None = Query(default=None, description="Filter by attachment presence"),
    skip: int = Query(default=0, ge=0, description="Number of results to skip for pagination"),
    limit: int = Query(default=50, ge=1, le=100, description="Number of results to return"),
    db: Session = Depends(get_db),
) -> SearchResultResponse:
    """Search messages with advanced filters.

    Supports partial matching - searching 'some' will match 'awesome', 'someone', etc.
    Searching 'budget request' will match 'budget approval request'.
    """
    query = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.folder),
            joinedload(Message.recipients),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
    )

    # Track whether we've explicitly joined the sender (User) table so
    # downstream filters don't accidentally re-join it.
    sender_joined = False

    # Keyword search in subject, body, and sender name/email so the
    # People tab can match results by sender (it filters client-side).
    if q:
        search_pattern = f"%{q}%"
        query = query.outerjoin(Message.sender)
        sender_joined = True
        query = query.filter(
            or_(
                Message.subject.ilike(search_pattern),
                Message.body_text.ilike(search_pattern),
                Message.body_html.ilike(search_pattern),
                User.name.ilike(search_pattern),
                User.email.ilike(search_pattern),
            )
        )

    # Subject filter
    if subject:
        subject_pattern = f"%{subject}%"
        query = query.filter(Message.subject.ilike(subject_pattern))

    # Optionally filter by folder
    if folder_id is not None:
        query = query.filter(Message.folder_id == folder_id)

    # Substring match against sender name/email — used by the People tab so
    # that searching "air" returns emails from "Airbnb" without competing
    # against subject/body matches in the limit=6 window.
    if sender_q:
        sender_pattern = f"%{sender_q}%"
        if not sender_joined:
            query = query.outerjoin(Message.sender)
            sender_joined = True
        query = query.filter(
            or_(User.name.ilike(sender_pattern), User.email.ilike(sender_pattern))
        )

    # Filter by sender email(s)
    if from_email:
        from_emails = [e.strip().lower() for e in from_email.split(',')]
        if not sender_joined:
            query = query.join(Message.sender)
            sender_joined = True
        query = query.filter(func.lower(User.email).in_(from_emails))

    # Filter by recipient email(s) - To
    if to_email:
        to_emails = [e.strip().lower() for e in to_email.split(',')]
        to_subquery = (
            db.query(MessageRecipient.message_id)
            .filter(
                and_(
                    func.lower(MessageRecipient.recipient_email).in_(to_emails),
                    MessageRecipient.recipient_type == 'to'
                )
            )
        )
        query = query.filter(Message.id.in_(to_subquery))

    # Filter by CC email(s)
    if cc_email:
        cc_emails = [e.strip().lower() for e in cc_email.split(',')]
        cc_subquery = (
            db.query(MessageRecipient.message_id)
            .filter(
                and_(
                    func.lower(MessageRecipient.recipient_email).in_(cc_emails),
                    MessageRecipient.recipient_type == 'cc'
                )
            )
        )
        query = query.filter(Message.id.in_(cc_subquery))

    # Filter by category
    if category_id is not None:
        category_subquery = (
            db.query(MessageCategory.message_id)
            .filter(MessageCategory.category_id == category_id)
        )
        query = query.filter(Message.id.in_(category_subquery))

    # Date range filters
    if date_from:
        try:
            from_date = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(Message.sent_at >= from_date)
        except ValueError:
            pass  # Invalid date format, skip filter

    if date_to:
        try:
            to_date = datetime.strptime(date_to, "%Y-%m-%d")
            # Add one day to include the entire end date
            to_date = to_date.replace(hour=23, minute=59, second=59)
            query = query.filter(Message.sent_at <= to_date)
        except ValueError:
            pass  # Invalid date format, skip filter

    # Read status filter
    if is_read is not None:
        query = query.filter(Message.is_read == is_read)

    # Attachments filter
    if has_attachments is not None:
        query = query.filter(Message.has_attachments == has_attachments)

    # Get total count before pagination
    total = query.count()

    # Get results ordered by sent_at desc (most recent first) with pagination
    messages = query.order_by(Message.sent_at.desc().nullslast()).offset(skip).limit(limit).all()

    # Transform to response schema
    from app.schemas.message import CategorySchema
    items = []
    for message in messages:
        sender = message.sender
        folder = message.folder
        recipients = [
            MessageRecipientSchema(
                email=r.recipient_email,
                name=r.recipient_name,
                type=r.recipient_type,
            )
            for r in message.recipients
        ]
        categories = [
            CategorySchema(
                id=msg_cat.category.id,
                name=msg_cat.category.name,
                color=msg_cat.category.color,
            )
            for msg_cat in message.categories
        ]
        items.append(
            SearchResultItem(
                id=message.id,
                thread_id=message.thread_id,
                sender=MessageSender(
                    id=sender.id,
                    name=sender.name,
                    email=sender.email,
                    profile_picture_url=sender.profile_picture_url,
                ),
                recipients=recipients,
                subject=message.subject,
                snippet=message.snippet,
                is_read=message.is_read,
                is_flagged=message.is_flagged,
                is_pinned=message.is_pinned,
                pinned_at=message.pinned_at,
                has_attachments=message.has_attachments,
                sent_at=message.sent_at,
                folder_name=folder.name,
                importance=message.importance,
                body_text=message.body_text,
                categories=categories,
                snoozed_until=message.snoozed_until,
            )
        )

    return SearchResultResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
        query=q or "Advanced search",
    )


@router.get("", response_model=MessageListResponse)
def get_messages(
    folder_id: int | None = Query(default=None, description="Filter by folder ID"),
    thread_id: int | None = Query(default=None, description="Filter by thread ID (for conversation view)"),
    is_read: bool | None = Query(default=None, description="Filter by read status"),
    is_flagged: bool | None = Query(default=None, description="Filter by flagged status"),
    has_attachments: bool | None = Query(default=None, description="Filter by attachment presence"),
    recipient_email: str | None = Query(default=None, description="Filter messages where recipient email matches (case-insensitive)"),
    importance: str | None = Query(default=None, description="Filter by importance level (low, normal, high)"),
    mentions_user: str | None = Query(default=None, description="Filter messages that mention user (name or email)"),
    inbox_view: str | None = Query(default=None, description="Filter by inbox view: 'focused' or 'other'"),
    skip: int = Query(default=0, ge=0, description="Number of messages to skip"),
    limit: int = Query(default=50, ge=1, le=100, description="Number of messages to return"),
    db: Session = Depends(get_db),
) -> MessageListResponse:
    """Get paginated list of messages."""
    from app.models.message_category import MessageCategory
    query = db.query(Message).options(
        joinedload(Message.sender),
        joinedload(Message.attachments),
        joinedload(Message.recipients),
        joinedload(Message.categories).joinedload(MessageCategory.category)
    )

    if folder_id is not None:
        query = query.filter(Message.folder_id == folder_id)

    # Sent Items is rendered as a single row per thread (matching Outlook's
    # conversation view of Sent). When the requested folder is Sent and the
    # caller isn't drilling into a specific thread, keep only the most
    # recent sent message per thread_id. Other folders are unaffected.
    is_sent_folder_request = False
    if folder_id is not None and thread_id is None:
        sent_folder = db.query(Folder).filter(Folder.id == folder_id).first()
        if sent_folder and sent_folder.slug == "sent":
            is_sent_folder_request = True
            latest_per_thread = (
                db.query(
                    Message.thread_id.label("tid"),
                    func.max(Message.id).label("rep_id"),
                )
                .filter(Message.folder_id == folder_id)
                .group_by(Message.thread_id)
                .subquery()
            )
            query = query.join(
                latest_per_thread,
                Message.id == latest_per_thread.c.rep_id,
            )

    if thread_id is not None:
        query = query.filter(Message.thread_id == thread_id)

    if is_read is not None:
        query = query.filter(Message.is_read == is_read)

    if is_flagged is not None:
        query = query.filter(Message.is_flagged == is_flagged)

    if has_attachments is not None:
        query = query.filter(Message.has_attachments == has_attachments)

    if importance is not None:
        query = query.filter(Message.importance == importance)

    if mentions_user is not None:
        # Search for mentions in body_text and body_html
        mention_pattern = f"%{mentions_user}%"
        query = query.filter(
            or_(
                Message.body_text.ilike(mention_pattern),
                Message.body_html.ilike(mention_pattern),
            )
        )

    if recipient_email is not None:
        from app.models.message_recipient import MessageRecipient
        query = query.join(MessageRecipient, Message.id == MessageRecipient.message_id).filter(
            func.lower(MessageRecipient.recipient_email) == func.lower(recipient_email)
        ).distinct()

    # Filter by inbox view (focused = exclude Promotions/Social, other = only Promotions/Social)
    if inbox_view is not None:
        promo_cat = db.query(Category).filter(Category.name == "Promotions").first()
        social_cat = db.query(Category).filter(Category.name == "Social").first()
        other_cat_ids = [c.id for c in [promo_cat, social_cat] if c]

        if other_cat_ids:
            other_msg_subquery = (
                db.query(MessageCategory.message_id)
                .filter(MessageCategory.category_id.in_(other_cat_ids))
            )
            if inbox_view == "focused":
                query = query.filter(~Message.id.in_(other_msg_subquery))
            elif inbox_view == "other":
                query = query.filter(Message.id.in_(other_msg_subquery))

    # Get total count
    total = query.count()

    # Determine if a content filter is applied (not just folder/inbox_view)
    # When a filter is applied, don't prioritize pinned messages in sort order
    has_content_filter = any([
        is_read is not None,
        is_flagged is not None,
        has_attachments is not None,
        recipient_email is not None,
        importance is not None,
        mentions_user is not None,
    ])

    # Drafts have sent_at = NULL; fall back to updated_at so they sort by
    # most-recently-edited rather than landing at the bottom via nullslast().
    sort_timestamp = func.coalesce(Message.sent_at, Message.updated_at)

    # Sort order: pinned first only when NO content filter is applied
    if has_content_filter:
        # When filter applied, sort by date only (pinned messages appear in their natural date position)
        messages = (
            query.order_by(sort_timestamp.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
    else:
        # Default: pinned first (by pinned_at asc), then by date desc
        messages = (
            query.order_by(Message.is_pinned.desc(), Message.pinned_at.asc().nullslast(), sort_timestamp.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    # Transform to response schema
    from app.schemas.message import AttachmentSchema, CategorySchema, MessageRecipientSchema

    # Batch-fetch the predecessor message snippet for each result. For each
    # (thread_id, sent_at) in the result set, find the message in the same
    # thread with the greatest sent_at strictly less than current sent_at,
    # and grab its snippet. Done in one query rather than per-message.
    predecessor_snippets: dict[int, str] = {}
    thread_ids_in_result = {m.thread_id for m in messages if m.thread_id and m.sent_at}
    if thread_ids_in_result:
        thread_msgs = (
            db.query(Message.id, Message.thread_id, Message.sent_at, Message.snippet)
            .filter(Message.thread_id.in_(thread_ids_in_result))
            .filter(Message.sent_at.isnot(None))
            .order_by(Message.thread_id, Message.sent_at.asc())
            .all()
        )
        # Group by thread_id; for each result message find the latest predecessor.
        by_thread: dict[int, list] = {}
        for row in thread_msgs:
            by_thread.setdefault(row.thread_id, []).append(row)
        for message in messages:
            if not message.thread_id or not message.sent_at:
                continue
            prev_row = None
            for row in by_thread.get(message.thread_id, []):
                if row.sent_at < message.sent_at:
                    prev_row = row  # keep walking — list is ascending, last hit wins
                else:
                    break
            if prev_row and prev_row.snippet:
                predecessor_snippets[message.id] = prev_row.snippet

    items = []
    for message in messages:
        sender = message.sender
        attachments = [
            AttachmentSchema(
                id=att.id,
                filename=att.filename,
                content_type=att.content_type,
                size_bytes=att.size_bytes,
                is_inline=att.is_inline,
                download_url=f"/api/attachments/{att.id}/download",
            )
            for att in message.attachments
            if not att.is_inline
        ]
        categories = [
            CategorySchema(
                id=msg_cat.category.id,
                name=msg_cat.category.name,
                color=msg_cat.category.color,
            )
            for msg_cat in message.categories
        ]
        recipients = [
            MessageRecipientSchema(
                email=r.recipient_email,
                name=r.recipient_name,
                type=r.recipient_type,
            )
            for r in message.recipients
        ]
        items.append(
            MessageListItem(
                id=message.id,
                thread_id=message.thread_id,
                sender=MessageSender(
                    id=sender.id,
                    name=sender.name,
                    email=sender.email,
                    profile_picture_url=sender.profile_picture_url,
                ),
                recipients=recipients,
                subject=message.subject,
                snippet=message.snippet,
                previous_message_snippet=predecessor_snippets.get(message.id),
                is_read=message.is_read,
                is_flagged=message.is_flagged,
                is_pinned=message.is_pinned,
                pinned_at=message.pinned_at,
                has_attachments=message.has_attachments,
                attachments=attachments,
                sent_at=message.sent_at,
                created_at=message.created_at,
                importance=message.importance,
                message_type=message.message_type,
                categories=categories,
                snoozed_until=message.snoozed_until,
                folder_id=message.folder_id,
                folder_slug=message.folder.slug if message.folder else None,
            )
        )

    return MessageListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
    )


# Registered before "/{message_id}": FastAPI matches routes in order, so the
# dynamic route used to capture "/snoozed" and answer 422 (not an integer).
@router.get("/snoozed")
def get_snoozed_messages(
    db: Session = Depends(get_db),
) -> list[dict]:
    """Get all snoozed messages."""
    from app.models.folder import Folder

    # Get the snoozed folder
    snoozed_folder = db.query(Folder).filter(Folder.slug == "snoozed").first()
    if not snoozed_folder:
        return []

    # Get all messages in the snoozed folder
    messages = (
        db.query(Message)
        .filter(Message.folder_id == snoozed_folder.id)
        .order_by(Message.snoozed_until.asc())
        .all()
    )

    return [
        {
            "id": msg.id,
            "subject": msg.subject,
            "snoozed_until": msg.snoozed_until.isoformat() if msg.snoozed_until else None,
            "original_folder_id": msg.original_folder_id,
        }
        for msg in messages
    ]


@router.get("/{message_id}", response_model=MessageDetailResponse)
def get_message(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Get a single message by ID with full details."""
    from app.models.message_category import MessageCategory
    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Fetch the snippet of the previous message in the same thread (latest
    # sent_at strictly less than this message's sent_at). Only needed for
    # the Sent view's reading-pane header, but cheap enough to always
    # compute. Returns None when there is no predecessor.
    previous_snippet: str | None = None
    if message.thread_id and message.sent_at:
        prev_message = (
            db.query(Message.snippet)
            .filter(
                Message.thread_id == message.thread_id,
                Message.sent_at.isnot(None),
                Message.sent_at < message.sent_at,
            )
            .order_by(Message.sent_at.desc())
            .first()
        )
        if prev_message and prev_message.snippet:
            previous_snippet = prev_message.snippet

    return build_message_detail_response(message, previous_message_snippet=previous_snippet)


@router.get("/thread/{thread_id}", response_model=list[MessageDetailResponse])
def get_thread_messages(
    thread_id: int,
    db: Session = Depends(get_db),
) -> list[MessageDetailResponse]:
    """Get all messages in a thread with full details, ordered by sent_at ascending."""
    from app.models.message_category import MessageCategory
    messages = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.thread_id == thread_id)
        .order_by(Message.sent_at.asc().nullslast())
        .all()
    )

    return [build_message_detail_response(message) for message in messages]


@router.patch("/{message_id}/read", response_model=MessageDetailResponse)
def mark_message_as_read(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Mark a message as read."""
    from app.models.message_category import MessageCategory
    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Mark as read if not already read
    if not message.is_read:
        message.is_read = True
        db.commit()
        db.refresh(message)
        # Reload categories after refresh
        db.refresh(message, ['categories'])

    return build_message_detail_response(message)


@router.patch("/{message_id}/unread", response_model=MessageDetailResponse)
def mark_message_as_unread(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Mark a message as unread."""
    from app.models.message_category import MessageCategory

    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Mark as unread if currently read
    if message.is_read:
        message.is_read = False
        db.commit()
        db.refresh(message)
        # Reload categories after refresh
        db.refresh(message, ['categories'])

    return build_message_detail_response(message)


@router.patch("/{message_id}/toggle-read", response_model=MessageDetailResponse)
def toggle_message_read_status(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Toggle the read/unread status of a message."""
    from app.models.message_category import MessageCategory

    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Toggle the read status
    message.is_read = not message.is_read
    db.commit()
    db.refresh(message)
    # Reload categories after refresh
    db.refresh(message, ['categories'])

    return build_message_detail_response(message)


@router.patch("/{message_id}/move")
def move_message_to_folder(
    message_id: int,
    folder_slug: str = Query(..., description="Target folder slug (e.g., 'deleted-items')"),
    db: Session = Depends(get_db),
) -> dict:
    """Move a message to a different folder."""
    from app.models.folder import Folder
    
    message = db.query(Message).filter(Message.id == message_id).first()

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Drafts are compose-only on the source side too: a draft must never
    # leave the Drafts folder via Move (it would land elsewhere still
    # flagged `is_draft=true`, producing a draft-styled row in a normal
    # folder). Drafts are only "moved" by sending (which clears the
    # flag) or by trashing (handled via the separate delete endpoint).
    if message.is_draft:
        raise HTTPException(
            status_code=400,
            detail="Draft messages cannot be moved — send the draft or discard it instead.",
        )

    # Find the target folder by slug
    target_folder = db.query(Folder).filter(Folder.slug == folder_slug).first()
    
    if not target_folder:
        raise HTTPException(status_code=404, detail=f"Folder '{folder_slug}' not found")

    # Drafts is compose-only — refuse to accept moved messages from any
    # folder. The UI hides the Drafts entry from Move/Copy menus and the
    # FolderPane blocks drops onto it, but this is the defense-in-depth
    # guard in case a request slips through (e.g. direct API call).
    if target_folder.slug == "drafts":
        raise HTTPException(
            status_code=400,
            detail="Drafts cannot accept moved messages — create a draft via compose instead.",
        )

    # Store the original folder_id for undo purposes
    original_folder_id = message.folder_id

    # Move the message
    message.folder_id = target_folder.id

    # Persist original_folder_id when moving INTO trash so Restore can return
    # the message to its prior folder. Clear it when moving OUT of trash so
    # subsequent restores fall back to Inbox.
    if target_folder.slug == "trash" and original_folder_id != target_folder.id:
        message.original_folder_id = original_folder_id
    elif target_folder.slug != "trash":
        message.original_folder_id = None

    # NOTE: deliberately do NOT flip `is_draft` here. Dragging an email
    # into Drafts should keep its original content (sender, recipients,
    # body) intact. Flipping the flag triggers Drafts-page logic that
    # re-opens the row in compose mode and rebuilds the To: field from
    # the message's existing recipients — for a received mail that
    # surfaces as the *current user* in the recipient slot. Users see
    # "the mail content changed" even though storage was unchanged.
    # The folder filter alone is enough to make the row appear in Drafts.

    db.commit()
    
    return {
        "success": True,
        "message_id": message_id,
        "original_folder_id": original_folder_id,
        "new_folder_id": target_folder.id,
        "new_folder_slug": target_folder.slug,
    }


@router.patch("/{message_id}/restore")
def restore_message_from_trash(
    message_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Restore a message from Deleted Items back to its original folder.

    Reads `original_folder_id` (set when the message was moved to trash) and
    moves the message back. Falls back to Inbox when the field is unset or
    points to a folder that no longer exists. The field is cleared after a
    successful restore.
    """
    from app.models.folder import Folder

    message = db.query(Message).filter(Message.id == message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    destination: Folder | None = None
    if message.original_folder_id:
        destination = db.query(Folder).filter(Folder.id == message.original_folder_id).first()
    if destination is None:
        destination = db.query(Folder).filter(Folder.slug == "inbox").first()
    if destination is None:
        raise HTTPException(status_code=500, detail="Inbox folder not found")

    message.folder_id = destination.id
    message.original_folder_id = None
    db.commit()

    return {
        "success": True,
        "message_id": message_id,
        "new_folder_id": destination.id,
        "new_folder_slug": destination.slug,
    }


@router.post("/{message_id}/copy")
def copy_message_to_folder(
    message_id: int,
    folder_slug: str = Query(..., description="Target folder slug (e.g., 'drafts')"),
    db: Session = Depends(get_db),
) -> dict:
    """Copy a message to a different folder."""
    from app.models.folder import Folder
    from app.models.attachment import Attachment
    from app.models.message_recipient import MessageRecipient
    
    message = db.query(Message).filter(Message.id == message_id).first()

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Source-side guard: copying a draft would duplicate its is_draft flag
    # into the target folder, creating a phantom draft-styled row in a
    # non-Drafts location. Drafts must always come from compose.
    if message.is_draft:
        raise HTTPException(
            status_code=400,
            detail="Draft messages cannot be copied — create a new draft via compose instead.",
        )

    # Find the target folder by slug
    target_folder = db.query(Folder).filter(Folder.slug == folder_slug).first()

    if not target_folder:
        raise HTTPException(status_code=404, detail=f"Folder '{folder_slug}' not found")

    # Drafts is compose-only — refuse to accept copied messages.
    if target_folder.slug == "drafts":
        raise HTTPException(
            status_code=400,
            detail="Drafts cannot accept copied messages — create a draft via compose instead.",
        )

    # Create a copy of the message
    new_message = Message(
        subject=message.subject,
        snippet=message.snippet,
        body_html=message.body_html,
        body_text=message.body_text,
        is_read=message.is_read,
        is_flagged=message.is_flagged,
        is_pinned=False,  # Reset pin status for copy
        pinned_at=None,
        has_attachments=message.has_attachments,
        importance=message.importance,
        sensitivity=message.sensitivity,
        is_draft=message.is_draft,
        sent_at=message.sent_at,
        folder_id=target_folder.id,
        sender_id=message.sender_id,
        thread_id=message.thread_id,
        in_reply_to_id=message.in_reply_to_id,
        conversation_index=message.conversation_index,
        message_type=message.message_type,  # Preserve message type
    )
    db.add(new_message)
    db.flush()  # Get the new message ID
    
    # Copy attachments
    attachments = db.query(Attachment).filter(Attachment.message_id == message_id).all()
    for attachment in attachments:
        new_attachment = Attachment(
            message_id=new_message.id,
            filename=attachment.filename,
            content_type=attachment.content_type,
            size_bytes=attachment.size_bytes,
            content_id=attachment.content_id,
            is_inline=attachment.is_inline,
        )
        db.add(new_attachment)
    
    # Copy recipients
    recipients = db.query(MessageRecipient).filter(MessageRecipient.message_id == message_id).all()
    for recipient in recipients:
        new_recipient = MessageRecipient(
            message_id=new_message.id,
            recipient_email=recipient.recipient_email,
            recipient_name=recipient.recipient_name,
            recipient_type=recipient.recipient_type,
        )
        db.add(new_recipient)
    
    db.commit()
    
    return {
        "success": True,
        "original_message_id": message_id,
        "new_message_id": new_message.id,
        "target_folder_id": target_folder.id,
        "target_folder_slug": target_folder.slug,
    }


def _get_or_create_deletions_folder(db: Session) -> Folder:
    """Return the system 'deletions' (recovery bin) folder, creating it lazily.

    Pre-existing databases seeded before the Deletions feature won't have this
    folder yet; instead of failing the delete, we create it on demand so the
    two-step delete flow keeps working without a migration.

    The create-side runs in a try/except IntegrityError block so concurrent
    first-use requests don't race each other into duplicate inserts: whichever
    transaction loses the unique-slug race rolls its insert back and re-reads
    the row the winner just committed.
    """
    folder = db.query(Folder).filter(Folder.slug == "deletions").first()
    if folder:
        return folder
    folder = Folder(
        user_id=None,
        parent_id=None,
        name="Deletions",
        slug="deletions",
        folder_type="system",
        icon="delete",
        is_favorite=False,
        is_visible=True,
        unread_count=0,
        total_count=0,
        sort_order=9,
    )
    db.add(folder)
    try:
        db.flush()
    except IntegrityError:
        # Another request created the folder in the gap between our SELECT
        # and INSERT. Drop our half-prepared insert and re-query — the
        # winner's row is now visible.
        db.rollback()
        existing = db.query(Folder).filter(Folder.slug == "deletions").first()
        if existing is None:
            raise  # Shouldn't happen; surface the real error if it does.
        return existing
    return folder


@router.delete("/{message_id}")
def delete_message_permanently(
    message_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a message from the database."""
    from app.models.attachment import Attachment
    from app.models.message_recipient import MessageRecipient
    
    message = db.query(Message).filter(Message.id == message_id).first()
    
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    trash_folder = db.query(Folder).filter(Folder.slug == "trash").first()

    # Step 1: deleting from Deleted Items soft-moves to the Deletions bin.
    if trash_folder and message.folder_id == trash_folder.id:
        deletions_folder = _get_or_create_deletions_folder(db)
        message.folder_id = deletions_folder.id
        # Preserve original_folder_id (set when message was first moved to
        # trash) so Recover can route back to where the user originally
        # deleted it from. Fall back to Inbox at recover time if missing.
        db.commit()
        return {
            "success": True,
            "message_id": message_id,
            "purged": False,
            "moved_to_folder_id": deletions_folder.id,
            "moved_to_folder_slug": "deletions",
            "message": "Message moved to Deletions",
        }

    # Step 2: deleting from Deletions (or anywhere else) physically removes it.
    # Bulk-delete child rows explicitly (matches the existing pattern for
    # attachments / recipients) — the ORM cascade on Message.categories is
    # set up too, but mixing bulk deletes with ORM cascade in the same
    # transaction can leave orphans depending on session sync, so being
    # explicit here keeps the join table clean.
    db.query(Attachment).filter(Attachment.message_id == message_id).delete()
    db.query(MessageRecipient).filter(MessageRecipient.message_id == message_id).delete()
    db.query(MessageCategory).filter(MessageCategory.message_id == message_id).delete()
    db.delete(message)
    db.commit()
    
    return {
        "success": True,
        "message_id": message_id,
        "message": "Message permanently deleted",
    }


@router.patch("/{message_id}/toggle-flag", response_model=MessageDetailResponse)
def toggle_message_flag_status(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Toggle the flagged/unflagged status of a message."""
    from app.models.message_category import MessageCategory

    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Toggle the flagged status
    message.is_flagged = not message.is_flagged
    db.commit()
    db.refresh(message)
    # Reload categories after refresh
    db.refresh(message, ['categories'])

    return build_message_detail_response(message)


@router.patch("/{message_id}/toggle-pin", response_model=MessageDetailResponse)
def toggle_message_pin_status(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Toggle the pinned/unpinned status of a message."""
    from app.models.message_category import MessageCategory

    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Toggle the pinned status and set/clear pinned_at timestamp
    from datetime import datetime
    message.is_pinned = not message.is_pinned
    message.pinned_at = datetime.utcnow() if message.is_pinned else None
    db.commit()
    db.refresh(message)
    # Reload categories after refresh
    db.refresh(message, ['categories'])

    return build_message_detail_response(message)


@router.patch("/{message_id}/snooze")
def snooze_message(
    message_id: int,
    until: datetime = Query(..., description="DateTime to snooze until (ISO 8601 format)"),
    db: Session = Depends(get_db),
) -> dict:
    """Snooze a message until a specified datetime."""
    from app.models.folder import Folder

    # Get the message
    message = db.query(Message).filter(Message.id == message_id).first()

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Get the snoozed folder
    snoozed_folder = db.query(Folder).filter(Folder.slug == "snoozed").first()
    if not snoozed_folder:
        raise HTTPException(status_code=404, detail="Snoozed folder not found")

    # Store the original folder before moving
    original_folder_id = message.folder_id

    # Move the message to the snoozed folder
    message.folder_id = snoozed_folder.id
    message.snoozed_until = until
    message.original_folder_id = original_folder_id

    db.commit()

    return {
        "success": True,
        "message_id": message_id,
        "snoozed_until": until.isoformat(),
        "original_folder_id": original_folder_id,
        "snoozed_folder_id": snoozed_folder.id,
        "message": "Message snoozed successfully",
    }


@router.patch("/{message_id}/unsnooze", response_model=MessageDetailResponse)
def unsnooze_message(
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Unsnooze a message, moving it back to its original folder."""
    from app.models.folder import Folder
    from app.models.message_category import MessageCategory

    # Get the message with all relationships
    message = (
        db.query(Message)
        .options(
            joinedload(Message.sender),
            joinedload(Message.recipients),
            joinedload(Message.attachments),
            joinedload(Message.categories).joinedload(MessageCategory.category)
        )
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Get the original folder
    if message.original_folder_id:
        original_folder = db.query(Folder).filter(Folder.id == message.original_folder_id).first()
        if original_folder:
            # Move back to original folder
            message.folder_id = original_folder.id
    else:
        # Fallback: move to inbox if no original folder stored
        inbox_folder = db.query(Folder).filter(Folder.slug == "inbox").first()
        if inbox_folder:
            message.folder_id = inbox_folder.id

    # Clear snooze fields
    message.snoozed_until = None
    message.original_folder_id = None

    db.commit()
    db.refresh(message)
    # Reload categories after refresh
    db.refresh(message, ['categories'])

    return build_message_detail_response(message)


@router.post("/{message_id}/categorize")
def categorize_message(
    message_id: int,
    category_id: int = Query(..., description="Category ID to assign to the message"),
    apply_to_thread: bool = Query(
        default=False,
        description=(
            "When true, mirror Outlook's conversation-view behaviour: the "
            "toggle is applied to every message in the same thread, not just "
            "the targeted message. The state of the targeted message decides "
            "the direction — if it currently has the category, ALL thread "
            "members lose it; otherwise ALL gain it (idempotent per row)."
        ),
    ),
    db: Session = Depends(get_db),
) -> dict:
    """Assign a category to a message (or remove if already assigned).

    With ``apply_to_thread=true`` the operation fans out to every message in
    the same conversation, matching Outlook's behaviour when a user
    categorises a conversation from the message list. The toggle direction
    is decided by the *target* message's current state so the action is
    deterministic regardless of how other thread members are tagged.
    """
    from app.models.message_category import MessageCategory
    from app.models.category import Category

    message = db.query(Message).filter(Message.id == message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Decide direction off the targeted message's current state. This stays
    # stable regardless of how many thread members already carry the tag.
    target_has_category = (
        db.query(MessageCategory)
        .filter(
            MessageCategory.message_id == message_id,
            MessageCategory.category_id == category_id,
        )
        .first()
        is not None
    )
    action = "removed" if target_has_category else "added"

    # Collect the message IDs to act on. When acting on a thread, include
    # every member; otherwise just the targeted message.
    if apply_to_thread and message.thread_id is not None:
        message_ids = [
            row.id
            for row in db.query(Message.id).filter(
                Message.thread_id == message.thread_id
            )
        ]
    else:
        message_ids = [message_id]

    affected = 0
    if action == "removed":
        # Idempotent: delete only rows that exist.
        for mid in message_ids:
            existing = (
                db.query(MessageCategory)
                .filter(
                    MessageCategory.message_id == mid,
                    MessageCategory.category_id == category_id,
                )
                .first()
            )
            if existing:
                db.delete(existing)
                affected += 1
    else:
        # Idempotent: insert only where the row is missing.
        existing_ids = {
            row.message_id
            for row in db.query(MessageCategory.message_id).filter(
                MessageCategory.message_id.in_(message_ids),
                MessageCategory.category_id == category_id,
            )
        }
        for mid in message_ids:
            if mid in existing_ids:
                continue
            db.add(MessageCategory(message_id=mid, category_id=category_id))
            affected += 1

    db.commit()

    return {
        "success": True,
        "message_id": message_id,
        "category_id": category_id,
        "action": action,
        "applied_to_thread": apply_to_thread and message.thread_id is not None,
        "affected_count": affected,
    }


@router.delete("/{message_id}/categorize")
def clear_message_categories(
    message_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Remove every category assignment from a single message."""
    from app.models.message_category import MessageCategory

    message = db.query(Message).filter(Message.id == message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    deleted = (
        db.query(MessageCategory)
        .filter(MessageCategory.message_id == message_id)
        .delete()
    )
    db.commit()
    return {"success": True, "message_id": message_id, "removed_count": deleted}


@router.post("/clear-categories")
def clear_categories_for_messages(
    message_ids: list[int],
    db: Session = Depends(get_db),
) -> dict:
    """Remove every category assignment for a batch of messages."""
    from app.models.message_category import MessageCategory

    if not message_ids:
        return {"success": True, "removed_count": 0, "message_ids": []}

    deleted = (
        db.query(MessageCategory)
        .filter(MessageCategory.message_id.in_(message_ids))
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"success": True, "removed_count": deleted, "message_ids": message_ids}


@router.post("/{message_id}/report-phishing")
def report_phishing(
    message_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Report a message as phishing.

    Matches Outlook's user-facing behaviour: the message is moved to the
    Junk Email folder (kept around so the user can still find it) and the
    sender is added to the blocked-senders list so future mail from them
    is auto-filtered. Real Outlook also forwards a copy to Microsoft's
    phishing-analysis pipeline; we don't model that here.
    """
    from app.models.blocked_sender import BlockedSender
    from app.models.folder import Folder

    message = (
        db.query(Message)
        .options(joinedload(Message.sender))
        .filter(Message.id == message_id)
        .first()
    )

    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    sender_email = message.sender.email

    # Move the message to Junk Email rather than deleting it.
    junk_folder = db.query(Folder).filter(Folder.slug == "junk").first()
    if not junk_folder:
        raise HTTPException(status_code=500, detail="Junk folder not found")
    message.folder_id = junk_folder.id

    # Block the sender's email address (if not already blocked) so future
    # mail from them goes straight to Junk too.
    existing_block = db.query(BlockedSender).filter(BlockedSender.email == sender_email).first()
    if not existing_block:
        blocked_sender = BlockedSender(email=sender_email)
        db.add(blocked_sender)

    db.commit()

    return {
        "success": True,
        "message_id": message_id,
        "sender_email": sender_email,
        "new_folder_slug": junk_folder.slug,
        "message": "Message moved to Junk Email and sender blocked",
    }


@router.post("/{message_id}/ignore-conversation")
def ignore_conversation(
    message_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """
    Ignore a conversation.
    
    This will move all messages for the selected conversation to Deleted Items (trash)
    from all folders except Sent Items. Finds all related messages by:
    - Same thread_id
    - Same normalized subject (removing Re:/Fwd: prefixes)
    - Same conversation_index (if available)
    - Messages linked via in_reply_to_id chain
    
    Also stores the ignored conversation for automatic future message filtering.
    Messages are moved to Deleted Items, not permanently deleted, so they can be recovered.
    """
    from app.models.folder import Folder
    from app.models.message_recipient import MessageRecipient
    from app.models.ignored_conversation import IgnoredConversation
    import re
    
    # Get the current user (using the same pattern as other endpoints)
    user_id = get_current_user_id(db)
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user_email = user.email
    
    # Get the message to find conversation identifiers
    message = db.query(Message).filter(Message.id == message_id).first()
    
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    thread_id = message.thread_id
    subject = message.subject
    conversation_index = message.conversation_index
    
    # Normalize subject by removing common prefixes (Re:, Fwd:, etc.)
    normalized_subject = re.sub(r'^(Re:|Fwd:|Fw:)\s*', '', subject, flags=re.IGNORECASE).strip()
    
    # Check if this conversation is already ignored
    existing_ignored = db.query(IgnoredConversation).filter(
        IgnoredConversation.user_id == user_id,
        IgnoredConversation.normalized_subject == normalized_subject
    ).first()
    
    if not existing_ignored:
        # Store the ignored conversation for future message filtering
        ignored_conversation = IgnoredConversation(
            user_id=user_id,
            thread_id=thread_id,
            normalized_subject=normalized_subject,
            conversation_index=conversation_index,
        )
        db.add(ignored_conversation)
    
    # Find the "sent" folder to exclude it
    sent_folder = db.query(Folder).filter(Folder.slug == "sent").first()
    sent_folder_id = sent_folder.id if sent_folder else None
    
    # Start with messages in the same thread
    message_ids_to_delete = set()
    
    # 1. Find all messages with the same thread_id
    thread_messages = db.query(Message.id).filter(Message.thread_id == thread_id).all()
    message_ids_to_delete.update([msg.id for msg in thread_messages])
    
    # 2. Find messages with the same normalized subject
    all_subjects = db.query(Message.id, Message.subject).all()
    for msg_id, msg_subject in all_subjects:
        normalized_msg_subject = re.sub(r'^(Re:|Fwd:|Fw:)\s*', '', msg_subject, flags=re.IGNORECASE).strip()
        if normalized_msg_subject == normalized_subject:
            message_ids_to_delete.add(msg_id)
    
    # 3. Find messages with the same conversation_index (if available)
    if conversation_index:
        conv_index_messages = db.query(Message.id).filter(Message.conversation_index == conversation_index).all()
        message_ids_to_delete.update([msg.id for msg in conv_index_messages])
    
    # 4. Find messages linked via in_reply_to_id chain (both ancestors and descendants)
    # Use iterative approach to avoid recursion depth issues
    reply_chain_ids = {message_id}
    to_process = {message_id}
    processed = set()
    
    while to_process:
        current_id = to_process.pop()
        if current_id in processed:
            continue
        processed.add(current_id)
        
        # Find messages that reply to this one (descendants)
        replies = db.query(Message.id).filter(Message.in_reply_to_id == current_id).all()
        for reply in replies:
            reply_id = reply.id
            if reply_id not in processed:
                reply_chain_ids.add(reply_id)
                to_process.add(reply_id)
        
        # Find the message this one replies to (ancestor)
        current_msg = db.query(Message).filter(Message.id == current_id).first()
        if current_msg and current_msg.in_reply_to_id:
            parent_id = current_msg.in_reply_to_id
            if parent_id not in processed:
                reply_chain_ids.add(parent_id)
                to_process.add(parent_id)
    
    message_ids_to_delete.update(reply_chain_ids)
    
    # Now get all messages to delete, but only those where the user is involved
    # (user is sender OR user is recipient), excluding Sent Items
    if message_ids_to_delete:
        # Get all message IDs where user is sender
        user_sender_message_ids = db.query(Message.id).filter(
            Message.id.in_(list(message_ids_to_delete)),
            Message.sender_id == user.id
        ).all()
        user_sender_ids = {msg.id for msg in user_sender_message_ids}
        
        # Get all message IDs where user is recipient
        user_recipient_message_ids = db.query(MessageRecipient.message_id).filter(
            MessageRecipient.message_id.in_(list(message_ids_to_delete)),
            func.lower(MessageRecipient.recipient_email) == func.lower(user_email)
        ).distinct().all()
        user_recipient_ids = {msg_id for (msg_id,) in user_recipient_message_ids}
        
        # Combine: messages where user is sender OR recipient
        user_message_ids = user_sender_ids | user_recipient_ids
        
        # Query messages to delete (only user's messages, excluding Sent Items)
        query = db.query(Message).filter(Message.id.in_(list(user_message_ids)))
        
        if sent_folder_id:
            query = query.filter(Message.folder_id != sent_folder_id)
        
        messages_to_delete = query.all()
        deleted_count = len(messages_to_delete)
        deleted_ids = [msg.id for msg in messages_to_delete]
        
        # Move messages to Deleted Items (trash) folder instead of permanently deleting
        trash_folder = db.query(Folder).filter(Folder.slug == "trash").first()
        if trash_folder:
            for msg in messages_to_delete:
                msg.folder_id = trash_folder.id
        else:
            # Fallback: if trash folder doesn't exist, permanently delete
            for msg in messages_to_delete:
                db.delete(msg)
        
        db.commit()
    else:
        deleted_count = 0
        deleted_ids = []
    
    return {
        "success": True,
        "thread_id": thread_id,
        "normalized_subject": normalized_subject,
        "conversation_index": conversation_index,
        "deleted_count": deleted_count,
        "deleted_message_ids": deleted_ids,
        "ignored_conversation_stored": not existing_ignored,
        "message": f"Deleted {deleted_count} message(s) from the conversation. Future messages in this conversation will be automatically deleted.",
    }


@router.post("/{message_id}/stop-ignoring")
def stop_ignoring_conversation(
    message_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """
    Stop ignoring a conversation.

    Inverse of `/ignore-conversation` — removes the IgnoredConversation row
    (so future messages in the thread aren't auto-trashed) and moves every
    message belonging to the conversation that's currently sitting in
    Deleted Items back to Inbox.
    """
    from app.models.folder import Folder
    from app.models.ignored_conversation import IgnoredConversation
    from app.models.message_recipient import MessageRecipient
    import re

    user_id = get_current_user_id(db)
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user_email = user.email

    message = db.query(Message).filter(Message.id == message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    thread_id = message.thread_id
    subject = message.subject or ""
    conversation_index = message.conversation_index
    normalized_subject = re.sub(r"^(Re:|Fwd:|Fw:)\s*", "", subject, flags=re.IGNORECASE).strip()

    # Drop the stored ignored-conversation entry (matched on user +
    # normalized subject, the same key used when storing on ignore).
    deleted_ignored = (
        db.query(IgnoredConversation)
        .filter(
            IgnoredConversation.user_id == user_id,
            IgnoredConversation.normalized_subject == normalized_subject,
        )
        .delete(synchronize_session=False)
    )

    # Find the Inbox and Trash folders.
    inbox_folder = db.query(Folder).filter(Folder.slug == "inbox").first()
    trash_folder = (
        db.query(Folder)
        .filter(Folder.slug.in_(["trash", "deleted"]))
        .first()
    )
    if not inbox_folder:
        raise HTTPException(status_code=500, detail="Inbox folder not found")

    # Collect conversation messages using the *same* four matching rules
    # as the ignore endpoint so the inverse action restores exactly what
    # was originally trashed:
    #   1. thread_id  2. normalized subject
    #   3. conversation_index  4. in_reply_to_id chain (ancestors + descendants)
    candidate_ids: set[int] = set()
    if thread_id is not None:
        candidate_ids.update(
            row.id
            for row in db.query(Message.id).filter(Message.thread_id == thread_id).all()
        )
    for row_id, row_subject in db.query(Message.id, Message.subject).all():
        normalized_row = re.sub(
            r"^(Re:|Fwd:|Fw:)\s*", "", row_subject or "", flags=re.IGNORECASE
        ).strip()
        if normalized_row == normalized_subject:
            candidate_ids.add(row_id)
    if conversation_index:
        candidate_ids.update(
            row.id
            for row in db.query(Message.id)
            .filter(Message.conversation_index == conversation_index)
            .all()
        )

    # Walk the in_reply_to_id chain in both directions (descendants:
    # rows whose in_reply_to_id points at a known id; ancestors: the
    # row's own in_reply_to_id). Iterative to avoid recursion limits.
    reply_chain_ids: set[int] = {message_id}
    to_process: set[int] = {message_id}
    processed: set[int] = set()
    while to_process:
        current_id = to_process.pop()
        if current_id in processed:
            continue
        processed.add(current_id)
        for row in db.query(Message.id).filter(Message.in_reply_to_id == current_id).all():
            if row.id not in processed:
                reply_chain_ids.add(row.id)
                to_process.add(row.id)
        current_msg = db.query(Message).filter(Message.id == current_id).first()
        if current_msg and current_msg.in_reply_to_id and current_msg.in_reply_to_id not in processed:
            reply_chain_ids.add(current_msg.in_reply_to_id)
            to_process.add(current_msg.in_reply_to_id)
    candidate_ids.update(reply_chain_ids)

    # Restrict to messages the current user actually owns (sender OR
    # recipient) — same scoping rule the /ignore-conversation endpoint
    # uses. Without this, conversation-key collisions (shared thread_id,
    # or "Re: hi"-style normalized subjects) could let this endpoint
    # pull another user's trashed messages into our Inbox.
    moved_ids: list[int] = []
    if candidate_ids and trash_folder is not None:
        candidate_list = list(candidate_ids)

        user_sender_ids = {
            row.id
            for row in db.query(Message.id)
            .filter(
                Message.id.in_(candidate_list),
                Message.sender_id == user.id,
            )
            .all()
        }
        user_recipient_ids = {
            row.message_id
            for row in db.query(MessageRecipient.message_id)
            .filter(
                MessageRecipient.message_id.in_(candidate_list),
                func.lower(MessageRecipient.recipient_email) == func.lower(user_email),
            )
            .distinct()
            .all()
        }
        user_owned_ids = user_sender_ids | user_recipient_ids

        if user_owned_ids:
            rows_to_move = (
                db.query(Message)
                .filter(
                    Message.id.in_(list(user_owned_ids)),
                    Message.folder_id == trash_folder.id,
                )
                .all()
            )
            for row in rows_to_move:
                row.folder_id = inbox_folder.id
                moved_ids.append(row.id)

    db.commit()

    return {
        "success": True,
        "message_id": message_id,
        "normalized_subject": normalized_subject,
        "removed_ignored_rows": int(deleted_ignored or 0),
        "moved_count": len(moved_ids),
        "moved_message_ids": moved_ids,
    }


@router.get("/ignored-conversations/list")
def list_ignored_conversations(
    db: Session = Depends(get_db),
) -> list[dict]:
    """
    List all ignored conversations for the current user.
    """
    from app.models.ignored_conversation import IgnoredConversation
    
    user_id = get_current_user_id(db)
    
    ignored = db.query(IgnoredConversation).filter(
        IgnoredConversation.user_id == user_id
    ).order_by(IgnoredConversation.created_at.desc()).all()
    
    return [
        {
            "id": ic.id,
            "thread_id": ic.thread_id,
            "normalized_subject": ic.normalized_subject,
            "conversation_index": ic.conversation_index,
            "created_at": ic.created_at.isoformat() if ic.created_at else None,
        }
        for ic in ignored
    ]


@router.delete("/ignored-conversations/{ignored_id}")
def unignore_conversation(
    ignored_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """
    Un-ignore a conversation (remove it from the ignored list).
    
    This will stop automatically deleting future messages in this conversation.
    """
    from app.models.ignored_conversation import IgnoredConversation
    
    user_id = get_current_user_id(db)
    
    ignored = db.query(IgnoredConversation).filter(
        IgnoredConversation.id == ignored_id,
        IgnoredConversation.user_id == user_id
    ).first()
    
    if not ignored:
        raise HTTPException(status_code=404, detail="Ignored conversation not found")
    
    normalized_subject = ignored.normalized_subject
    db.delete(ignored)
    db.commit()
    
    return {
        "success": True,
        "id": ignored_id,
        "normalized_subject": normalized_subject,
        "message": "Conversation un-ignored. Future messages will no longer be automatically deleted.",
    }


@router.post("/ignored-conversations/unignore-by-subject")
def unignore_conversation_by_subject(
    subject: str = Query(..., description="The subject to un-ignore (will be normalized)"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Un-ignore a conversation by subject.
    
    This is useful when you don't have the ignored_id but know the subject.
    """
    from app.models.ignored_conversation import IgnoredConversation
    
    user_id = get_current_user_id(db)
    
    # Normalize the subject
    normalized_subject = re.sub(r'^(Re:|Fwd:|Fw:)\s*', '', subject, flags=re.IGNORECASE).strip()
    
    ignored = db.query(IgnoredConversation).filter(
        IgnoredConversation.user_id == user_id,
        IgnoredConversation.normalized_subject == normalized_subject
    ).first()
    
    if not ignored:
        raise HTTPException(status_code=404, detail="Ignored conversation not found")
    
    ignored_id = ignored.id
    db.delete(ignored)
    db.commit()
    
    return {
        "success": True,
        "id": ignored_id,
        "normalized_subject": normalized_subject,
        "message": "Conversation un-ignored. Future messages will no longer be automatically deleted.",
    }


def check_and_delete_ignored_message(db: Session, message: Message) -> bool:
    """
    Check if a message belongs to an ignored conversation and move it to Deleted Items if so.
    
    This function should be called when a new message is created/received.
    Messages are moved to Deleted Items (trash), not permanently deleted.
    
    Returns True if the message was moved/deleted, False otherwise.
    """
    from app.models.ignored_conversation import IgnoredConversation
    from app.models.folder import Folder
    from app.models.message_recipient import MessageRecipient
    
    # Get the current user
    user = db.query(User).first()
    if not user:
        return False
    
    user_id = user.id
    user_email = user.email
    
    # Check if user is involved with this message
    is_sender = message.sender_id == user_id
    is_recipient = db.query(MessageRecipient).filter(
        MessageRecipient.message_id == message.id,
        func.lower(MessageRecipient.recipient_email) == func.lower(user_email)
    ).first() is not None
    
    if not is_sender and not is_recipient:
        return False
    
    # Get the sent folder to exclude
    sent_folder = db.query(Folder).filter(Folder.slug == "sent").first()
    if sent_folder and message.folder_id == sent_folder.id:
        return False  # Don't delete messages in Sent Items
    
    # Normalize the message subject
    normalized_subject = re.sub(r'^(Re:|Fwd:|Fw:)\s*', '', message.subject, flags=re.IGNORECASE).strip()
    
    # Check if this conversation is ignored
    is_ignored = db.query(IgnoredConversation).filter(
        IgnoredConversation.user_id == user_id,
        (
            (IgnoredConversation.normalized_subject == normalized_subject) |
            (IgnoredConversation.thread_id == message.thread_id) |
            (
                (IgnoredConversation.conversation_index == message.conversation_index) &
                (message.conversation_index != None)
            )
        )
    ).first()
    
    if is_ignored:
        # Move message to Deleted Items (trash) folder instead of permanently deleting
        trash_folder = db.query(Folder).filter(Folder.slug == "trash").first()
        if trash_folder:
            message.folder_id = trash_folder.id
            db.commit()
            return True
        else:
            # Fallback: if trash folder doesn't exist, permanently delete
            db.delete(message)
            db.commit()
            return True
    
    return False


@router.post("", response_model=MessageDetailResponse, status_code=status.HTTP_201_CREATED)
def create_message(
    payload: MessageCreate,
    db: Session = Depends(get_db),
) -> MessageDetailResponse:
    """Create and send a new message (saves to Sent Items folder)."""
    from app.models.folder import Folder
    from app.models.message_recipient import MessageRecipient
    from app.models.thread import Thread

    user_id = get_current_user_id(db)

    # Get the Sent Items folder for the current user
    sent_folder = db.query(Folder).filter(
        Folder.slug == "sent",
    ).first()

    if not sent_folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sent Items folder not found",
        )

    now = datetime.utcnow()
    
    # Use existing thread if provided (for forwards/replies), otherwise create new
    if payload.thread_id:
        thread = db.query(Thread).filter(Thread.id == payload.thread_id).first()
        if thread:
            # Update thread metadata
            thread.last_message_at = now
            thread.message_count += 1
            thread.snippet = payload.body_text[:255] if payload.body_text else ""
        else:
            # Thread not found, create new one
            thread = Thread(
                user_id=user_id,
                subject=payload.subject or "(No subject)",
                snippet=payload.body_text[:255] if payload.body_text else "",
                last_message_at=now,
                message_count=1,
                has_attachments=False,
                importance=payload.importance,
            )
            db.add(thread)
            db.flush()
    else:
        # Create a new thread for this message
        thread = Thread(
            user_id=user_id,
            subject=payload.subject or "(No subject)",
            snippet=payload.body_text[:255] if payload.body_text else "",
            last_message_at=now,
            message_count=1,
            has_attachments=False,
            importance=payload.importance,
        )
        db.add(thread)
        db.flush()  # Get thread ID

    # Determine message type based on subject prefix or explicit type
    message_type = payload.message_type
    if not message_type or message_type == "new":
        # Auto-detect from subject prefix if not explicitly set
        subject_lower = (payload.subject or "").lower()
        if subject_lower.startswith("re:") or subject_lower.startswith("re :"):
            message_type = "reply"
        elif subject_lower.startswith("fwd:") or subject_lower.startswith("fw:") or subject_lower.startswith("fwd :") or subject_lower.startswith("fw :"):
            message_type = "forward"
        else:
            message_type = "new"
    
    # Create the message
    message = Message(
        folder_id=sent_folder.id,
        thread_id=thread.id,
        sender_id=user_id,
        in_reply_to_id=payload.in_reply_to_id,  # Link to original message
        subject=payload.subject or "(No subject)",
        body_html=payload.body_html,
        body_text=payload.body_text,
        snippet=payload.body_text[:255] if payload.body_text else "",
        is_read=True,  # Sent messages are always read
        is_draft=False,
        has_attachments=False,
        importance=payload.importance,
        sent_at=now,
        message_type=message_type,  # Track if this is a reply or forward
    )
    db.add(message)
    db.flush()  # Get message ID

    # Add recipients
    all_recipients = []
    for recipient in payload.to:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="to",
        )
        db.add(msg_recipient)
        all_recipients.append(msg_recipient)

    for recipient in payload.cc:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="cc",
        )
        db.add(msg_recipient)
        all_recipients.append(msg_recipient)

    for recipient in payload.bcc:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="bcc",
        )
        db.add(msg_recipient)
        all_recipients.append(msg_recipient)

    # Create messages in recipient inboxes (for demo environment)
    # Get all unique recipient emails (to, cc, bcc)
    # Note: In a real system, we would create copies of the message in each recipient's inbox.
    # For this demo with a shared inbox, we skip this to avoid duplicates in the thread view.
    # The sent message only goes to the Sent folder.

    # Create attachments if any
    from app.models.attachment import Attachment
    
    if payload.attachments:
        for attachment_data in payload.attachments:
            attachment = Attachment(
                message_id=message.id,
                filename=attachment_data.filename,
                content_type=attachment_data.content_type,
                size_bytes=attachment_data.size_bytes,
                file_data=attachment_data.file_data,
                is_inline=attachment_data.is_inline,
                content_id=attachment_data.content_id,
            )
            db.add(attachment)
        
        # Update has_attachments flag
        message.has_attachments = True
        thread.has_attachments = True

    # Update folder counts
    sent_folder.total_count += 1
    
    db.commit()
    db.refresh(message)

    # Reload message with all relationships for response
    db.refresh(message, ['sender', 'recipients', 'attachments', 'categories'])
    
    return build_message_detail_response(message)


# --- Draft Endpoints ---

from app.schemas.message import DraftCreate, DraftResponse


@router.post("/drafts", response_model=DraftResponse, status_code=status.HTTP_201_CREATED)
def create_draft(
    payload: DraftCreate,
    db: Session = Depends(get_db),
) -> DraftResponse:
    """Create a new draft email."""
    from app.models.folder import Folder
    from app.models.thread import Thread
    from app.models.message_recipient import MessageRecipient

    user_id = get_current_user_id(db)
    
    # Find drafts folder
    drafts_folder = db.query(Folder).filter(
        Folder.slug == "drafts"
    ).first()
    
    if not drafts_folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Drafts folder not found"
        )

    now = datetime.utcnow()
    
    # Create a new thread for this draft
    thread = Thread(
        user_id=user_id,
        subject=payload.subject or "(No subject)",
        snippet=payload.body_text[:255] if payload.body_text else "",
        last_message_at=now,
        message_count=1,
        has_attachments=False,
        importance=payload.importance,
    )
    db.add(thread)
    db.flush()

    # Create the draft message
    message = Message(
        folder_id=drafts_folder.id,
        thread_id=thread.id,
        sender_id=user_id,
        subject=payload.subject or "(No subject)",
        body_html=payload.body_html,
        body_text=payload.body_text,
        snippet=payload.body_text[:255] if payload.body_text else "",
        is_read=True,
        is_draft=True,
        has_attachments=False,
        importance=payload.importance,
        sent_at=None,
    )
    db.add(message)
    db.flush()

    # Add recipients
    recipients_to = []
    recipients_cc = []
    recipients_bcc = []
    
    for recipient in payload.to:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="to",
        )
        db.add(msg_recipient)
        recipients_to.append(MessageRecipientSchema(
            email=recipient.email,
            name=recipient.name,
            type="to",
        ))

    for recipient in payload.cc:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="cc",
        )
        db.add(msg_recipient)
        recipients_cc.append(MessageRecipientSchema(
            email=recipient.email,
            name=recipient.name,
            type="cc",
        ))

    for recipient in payload.bcc:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="bcc",
        )
        db.add(msg_recipient)
        recipients_bcc.append(MessageRecipientSchema(
            email=recipient.email,
            name=recipient.name,
            type="bcc",
        ))

    # Create attachments if any
    from app.models.attachment import Attachment as AttachmentModel
    from app.schemas.message import AttachmentSchema

    attachments_response = []
    if payload.attachments:
        for attachment_data in payload.attachments:
            attachment = AttachmentModel(
                message_id=message.id,
                filename=attachment_data.filename,
                content_type=attachment_data.content_type,
                size_bytes=attachment_data.size_bytes,
                file_data=attachment_data.file_data,
                is_inline=attachment_data.is_inline,
                content_id=attachment_data.content_id,
            )
            db.add(attachment)
            db.flush()
            attachments_response.append(AttachmentSchema(
                id=attachment.id,
                filename=attachment.filename,
                content_type=attachment.content_type,
                size_bytes=attachment.size_bytes,
                is_inline=attachment.is_inline,
                download_url=f"/api/attachments/{attachment.id}/download",
            ))
        
        # Update has_attachments flag
        message.has_attachments = True
        thread.has_attachments = True

    # Update folder counts
    drafts_folder.total_count += 1
    
    db.commit()
    db.refresh(message)

    return DraftResponse(
        id=message.id,
        subject=message.subject,
        body_html=message.body_html,
        body_text=message.body_text,
        to=recipients_to,
        cc=recipients_cc,
        bcc=recipients_bcc,
        importance=message.importance,
        attachments=attachments_response,
        created_at=message.created_at,
        updated_at=message.updated_at,
    )


@router.put("/drafts/{draft_id}", response_model=DraftResponse)
def update_draft(
    draft_id: int,
    payload: DraftCreate,
    db: Session = Depends(get_db),
) -> DraftResponse:
    """Update an existing draft email."""
    from app.models.message_recipient import MessageRecipient
    from app.models.folder import Folder

    # Get the draft - first try with is_draft=True
    message = db.query(Message).filter(
        Message.id == draft_id,
        Message.is_draft == True
    ).first()
    
    # If not found, check if it's in the Drafts folder (handle data inconsistency)
    if not message:
        # Look for the message in the Drafts folder
        drafts_folder = db.query(Folder).filter(Folder.slug == "drafts").first()
        if drafts_folder:
            message = db.query(Message).filter(
                Message.id == draft_id,
                Message.folder_id == drafts_folder.id
            ).first()
            # If found in drafts folder, fix the is_draft flag
            if message:
                message.is_draft = True
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Draft not found"
        )

    # Update message fields
    message.subject = payload.subject or "(No subject)"
    message.body_html = payload.body_html
    message.body_text = payload.body_text
    message.snippet = payload.body_text[:255] if payload.body_text else ""
    message.importance = payload.importance
    message.updated_at = datetime.utcnow()

    # Update thread subject
    if message.thread:
        message.thread.subject = message.subject

    # Delete existing recipients and recreate
    db.query(MessageRecipient).filter(MessageRecipient.message_id == draft_id).delete()
    
    recipients_to = []
    recipients_cc = []
    recipients_bcc = []
    
    for recipient in payload.to:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="to",
        )
        db.add(msg_recipient)
        recipients_to.append(MessageRecipientSchema(
            email=recipient.email,
            name=recipient.name,
            type="to",
        ))

    for recipient in payload.cc:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="cc",
        )
        db.add(msg_recipient)
        recipients_cc.append(MessageRecipientSchema(
            email=recipient.email,
            name=recipient.name,
            type="cc",
        ))

    for recipient in payload.bcc:
        msg_recipient = MessageRecipient(
            message_id=message.id,
            recipient_email=recipient.email,
            recipient_name=recipient.name,
            recipient_type="bcc",
        )
        db.add(msg_recipient)
        recipients_bcc.append(MessageRecipientSchema(
            email=recipient.email,
            name=recipient.name,
            type="bcc",
        ))

    # Handle attachments - delete existing and recreate
    from app.models.attachment import Attachment as AttachmentModel
    from app.schemas.message import AttachmentSchema

    # Delete existing attachments
    db.query(AttachmentModel).filter(AttachmentModel.message_id == draft_id).delete()
    
    attachments_response = []
    if payload.attachments:
        for attachment_data in payload.attachments:
            attachment = AttachmentModel(
                message_id=message.id,
                filename=attachment_data.filename,
                content_type=attachment_data.content_type,
                size_bytes=attachment_data.size_bytes,
                file_data=attachment_data.file_data,
                is_inline=attachment_data.is_inline,
                content_id=attachment_data.content_id,
            )
            db.add(attachment)
            db.flush()
            attachments_response.append(AttachmentSchema(
                id=attachment.id,
                filename=attachment.filename,
                content_type=attachment.content_type,
                size_bytes=attachment.size_bytes,
                is_inline=attachment.is_inline,
                download_url=f"/api/attachments/{attachment.id}/download",
            ))
        
        # Update has_attachments flag
        message.has_attachments = True
        if message.thread:
            message.thread.has_attachments = True
    else:
        message.has_attachments = False

    db.commit()
    db.refresh(message)

    return DraftResponse(
        id=message.id,
        subject=message.subject,
        body_html=message.body_html,
        body_text=message.body_text,
        to=recipients_to,
        cc=recipients_cc,
        bcc=recipients_bcc,
        importance=message.importance,
        attachments=attachments_response,
        created_at=message.created_at,
        updated_at=message.updated_at,
    )


@router.delete(
    "/drafts/{draft_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
)
def delete_draft(
    draft_id: int,
    db: Session = Depends(get_db),
) -> Response:
    """Delete a draft email."""
    # Get the draft
    message = db.query(Message).filter(
        Message.id == draft_id,
        Message.is_draft == True
    ).first()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Draft not found"
        )

    # Get folder to update count
    folder = message.folder
    
    # Delete the message (cascade will delete recipients)
    db.delete(message)
    
    # Update folder count
    if folder:
        folder.total_count = max(0, folder.total_count - 1)
    
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)