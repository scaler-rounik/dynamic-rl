"""Search API endpoints for suggestions and recent searches."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.message import Message
from app.models.message_recipient import MessageRecipient
from app.models.recent_search import RecentSearch
from app.models.user import User

router = APIRouter(prefix="/search", tags=["search"])


# --- Schemas ---

class ContactSuggestion(BaseModel):
    """Schema for a contact suggestion."""

    name: str
    email: str
    profile_picture_url: str | None = None

    class Config:
        from_attributes = True


class SuggestionsResponse(BaseModel):
    """Schema for suggestions response."""

    contacts: list[ContactSuggestion]


class RecentSearchItem(BaseModel):
    """Schema for a recent search item."""

    id: int
    query: str
    searched_at: datetime

    class Config:
        from_attributes = True


class RecentSearchesResponse(BaseModel):
    """Schema for recent searches response."""

    items: list[RecentSearchItem]


class CreateRecentSearchRequest(BaseModel):
    """Schema for creating a recent search."""

    query: str


# --- Helper functions ---

# --- Endpoints ---

@router.get("/suggestions", response_model=SuggestionsResponse)
def get_search_suggestions(
    db: Session = Depends(get_db),
    q: str | None = None,
    limit: int = 10,
) -> SuggestionsResponse:
    """
    Get contact suggestions for search autocomplete.

    Returns contacts derived from:
    1. Message senders (people who have sent messages)
    2. Message recipients (people who have received messages)

    Results are deduplicated and limited.
    If 'q' query parameter is provided, filters by name or email containing the query.
    """
    user_id = get_current_user_id(db)
    contacts: dict[str, ContactSuggestion] = {}
    query_lower = q.lower() if q else None

    # Get unique senders from messages (excluding current user)
    senders_query = (
        db.query(User)
        .join(Message, Message.sender_id == User.id)
        .filter(User.id != user_id)
    )
    
    if query_lower:
        senders_query = senders_query.filter(
            (func.lower(User.email).contains(query_lower)) |
            (func.lower(User.name).contains(query_lower))
        )
    
    senders = senders_query.distinct().limit(limit * 2).all()

    for sender in senders:
        if sender.email not in contacts:
            contacts[sender.email] = ContactSuggestion(
                name=sender.name,
                email=sender.email,
                profile_picture_url=sender.profile_picture_url,
            )

    # Get unique recipients from messages sent by current user
    recipients_query = (
        db.query(
            MessageRecipient.recipient_email,
            MessageRecipient.recipient_name,
        )
        .join(Message, Message.id == MessageRecipient.message_id)
        .filter(Message.sender_id == user_id)
    )
    
    if query_lower:
        recipients_query = recipients_query.filter(
            (func.lower(MessageRecipient.recipient_email).contains(query_lower)) |
            (func.lower(MessageRecipient.recipient_name).contains(query_lower))
        )
    
    recipients = (
        recipients_query
        .distinct(MessageRecipient.recipient_email)
        .limit(limit * 2)
        .all()
    )

    for email, name in recipients:
        if email and email not in contacts:
            contacts[email] = ContactSuggestion(
                name=name or email.split("@")[0],
                email=email,
                profile_picture_url=None,
            )

    # Sort by name and limit
    sorted_contacts = sorted(contacts.values(), key=lambda c: c.name.lower())[:limit]

    return SuggestionsResponse(contacts=sorted_contacts)


@router.get("/recent", response_model=RecentSearchesResponse)
def get_recent_searches(
    db: Session = Depends(get_db),
    limit: int = 10,
) -> RecentSearchesResponse:
    """Get recent searches for the current user."""
    user_id = get_current_user_id(db)

    recent_searches = (
        db.query(RecentSearch)
        .filter(RecentSearch.user_id == user_id)
        .order_by(RecentSearch.searched_at.desc())
        .limit(limit)
        .all()
    )

    items = [
        RecentSearchItem(
            id=search.id,
            query=search.query,
            searched_at=search.searched_at,
        )
        for search in recent_searches
    ]

    return RecentSearchesResponse(items=items)


@router.post("/recent", response_model=RecentSearchItem, status_code=status.HTTP_201_CREATED)
def create_recent_search(
    request: CreateRecentSearchRequest,
    db: Session = Depends(get_db),
) -> RecentSearchItem:
    """
    Save a search query to recent searches.

    If the same query exists, update its timestamp instead of creating a duplicate.
    Keeps only the last 20 searches per user.
    """
    user_id = get_current_user_id(db)
    query_text = request.query.strip()

    if not query_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty",
        )

    # Check if this query already exists for the user
    existing_search = (
        db.query(RecentSearch)
        .filter(
            RecentSearch.user_id == user_id,
            func.lower(RecentSearch.query) == func.lower(query_text),
        )
        .first()
    )

    if existing_search:
        # Update the timestamp
        existing_search.searched_at = datetime.utcnow()
        db.commit()
        db.refresh(existing_search)
        return RecentSearchItem(
            id=existing_search.id,
            query=existing_search.query,
            searched_at=existing_search.searched_at,
        )

    # Create new recent search
    new_search = RecentSearch(
        user_id=user_id,
        query=query_text,
        searched_at=datetime.utcnow(),
    )
    db.add(new_search)
    db.commit()
    db.refresh(new_search)

    # Clean up old searches (keep only last 20)
    old_searches = (
        db.query(RecentSearch)
        .filter(RecentSearch.user_id == user_id)
        .order_by(RecentSearch.searched_at.desc())
        .offset(20)
        .all()
    )
    for old_search in old_searches:
        db.delete(old_search)
    db.commit()

    return RecentSearchItem(
        id=new_search.id,
        query=new_search.query,
        searched_at=new_search.searched_at,
    )


@router.delete("/recent/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recent_search(
    search_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a specific recent search."""
    user_id = get_current_user_id(db)

    search = (
        db.query(RecentSearch)
        .filter(
            RecentSearch.id == search_id,
            RecentSearch.user_id == user_id,
        )
        .first()
    )

    if not search:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recent search not found",
        )

    db.delete(search)
    db.commit()


@router.delete("/recent", status_code=status.HTTP_204_NO_CONTENT)
def clear_recent_searches(
    db: Session = Depends(get_db),
) -> None:
    """Clear all recent searches for the current user."""
    user_id = get_current_user_id(db)

    db.query(RecentSearch).filter(RecentSearch.user_id == user_id).delete()
    db.commit()
