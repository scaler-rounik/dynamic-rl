"""Welcome-screen endpoints: profile, recent items, curated spaces."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbSession
from app.models import CuratedSpace, RecentItem
from app.models.agreement import Agreement
from app.schemas.welcome import (
    ClearRecentResponse,
    CuratedSpaceListResponse,
    CuratedSpaceSchema,
    ProfileResponse,
    RecentItemSchema,
    RecentListResponse,
    SharedByYouCreateRequest,
    SharingUpdateRequest,
    StarUpdateRequest,
)
from app.services.current_user import get_current_user, get_current_user_id

router = APIRouter(prefix="/v1", tags=["welcome"])


def _first_name(full: str) -> str:
    return full.split()[0] if full else ""


@router.get("/profile", response_model=ProfileResponse)
def get_profile(db: Session = DbSession) -> ProfileResponse:
    user = get_current_user(db)
    first = _first_name(user.name)
    return ProfileResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        first_name=first,
        avatar_initial=(first[:1] or user.name[:1] or "U").upper(),
    )


@router.get("/recent", response_model=RecentListResponse)
def list_recent(db: Session = DbSession) -> RecentListResponse:
    user_id = get_current_user_id()
    rows = (
        db.query(RecentItem)
        .filter(RecentItem.user_id == user_id)
        .order_by(RecentItem.opened_at.desc())
        .all()
    )
    items: list[RecentItemSchema] = [
        RecentItemSchema(
            id=r.id,
            name=r.name,
            kind=r.kind,
            sharing=r.sharing,
            size_bytes=r.size_bytes,
            opened_at=r.opened_at,
            starred=bool(r.starred),
            file_path=r.file_path,
        )
        for r in rows
    ]

    # Agreements are surfaced in Recent alongside files: they use the same
    # sort key (most-recent activity), but render with a distinct
    # "AGREEMENT • X of Y completed" subtitle and no sharing/size cells.
    # We fetch them inline rather than mirroring into recent_items so the
    # completion counts stay live as recipients sign — no projection to
    # keep in sync.
    agreement_rows = (
        db.query(Agreement)
        .options(selectinload(Agreement.recipients))
        .filter(Agreement.sender_id == user_id)
        .order_by(Agreement.updated_at.desc())
        .all()
    )
    for a in agreement_rows:
        completed = sum(
            1
            for recipient in a.recipients
            if recipient.status == "signed"
        )
        items.append(
            RecentItemSchema(
                id=a.id,
                name=a.name,
                kind="agreement",
                sharing=None,
                size_bytes=None,
                opened_at=a.updated_at or a.sent_at,
                starred=False,
                file_path=None,
                completed_count=completed,
                total_count=len(a.recipients),
            )
        )

    items.sort(key=lambda i: i.opened_at, reverse=True)
    return RecentListResponse(items=items)


@router.delete("/recent", response_model=ClearRecentResponse)
def clear_recent(db: Session = DbSession) -> ClearRecentResponse:
    deleted = (
        db.query(RecentItem)
        .filter(RecentItem.user_id == get_current_user_id())
        .delete(synchronize_session=False)
    )
    db.commit()
    return ClearRecentResponse(cleared=int(deleted))


@router.delete("/recent/{item_id}", response_model=ClearRecentResponse)
def remove_recent(item_id: str, db: Session = DbSession) -> ClearRecentResponse:
    deleted = (
        db.query(RecentItem)
        .filter(
            RecentItem.user_id == get_current_user_id(),
            RecentItem.id == item_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return ClearRecentResponse(cleared=int(deleted))


@router.post("/recent/{item_id}/touch", response_model=RecentItemSchema)
def touch_recent(
    item_id: str,
    db: Session = DbSession,
) -> RecentItemSchema:
    """Bump ``opened_at`` to now.

    Called by the viewer when a file is opened so the welcome-screen Recent
    table reflects the most recent access time. The row is created if it
    doesn't exist yet — this matches the upload path where /api/files/upload
    pre-seeds a RecentItem, but lets older files (or backfilled rows that
    pre-date that behaviour) become visible the first time they're opened.
    """
    item = (
        db.query(RecentItem)
        .filter(
            RecentItem.user_id == get_current_user_id(),
            RecentItem.id == item_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Recent item not found")
    item.opened_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(item)
    return RecentItemSchema(
        id=item.id,
        name=item.name,
        kind=item.kind,
        sharing=item.sharing,
        size_bytes=item.size_bytes,
        opened_at=item.opened_at,
        starred=bool(item.starred),
        file_path=item.file_path,
    )


@router.patch("/recent/{item_id}/sharing", response_model=RecentItemSchema)
def update_sharing(
    item_id: str,
    body: SharingUpdateRequest,
    db: Session = DbSession,
) -> RecentItemSchema:
    """Update the ``sharing`` label on a Recent row.

    Used by the Recent details rail's "Unshare file" action: flips the row
    from ``Shared`` to ``Only you`` so the file remains in Recent but no
    longer appears under "Shared by you".
    """
    item = (
        db.query(RecentItem)
        .filter(
            RecentItem.user_id == get_current_user_id(),
            RecentItem.id == item_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Recent item not found")
    item.sharing = body.sharing
    db.commit()
    db.refresh(item)
    return RecentItemSchema(
        id=item.id,
        name=item.name,
        kind=item.kind,
        sharing=item.sharing,
        size_bytes=item.size_bytes,
        opened_at=item.opened_at,
        starred=bool(item.starred),
        file_path=item.file_path,
    )


@router.patch("/recent/{item_id}/star", response_model=RecentItemSchema)
def update_star(
    item_id: str,
    body: StarUpdateRequest,
    db: Session = DbSession,
) -> RecentItemSchema:
    item = (
        db.query(RecentItem)
        .filter(
            RecentItem.user_id == get_current_user_id(),
            RecentItem.id == item_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Recent item not found")
    item.starred = 1 if body.starred else 0
    db.commit()
    db.refresh(item)
    return RecentItemSchema(
        id=item.id,
        name=item.name,
        kind=item.kind,
        sharing=item.sharing,
        size_bytes=item.size_bytes,
        opened_at=item.opened_at,
        starred=bool(item.starred),
        file_path=item.file_path,
    )


@router.get("/curated-spaces", response_model=CuratedSpaceListResponse)
def list_curated_spaces(db: Session = DbSession) -> CuratedSpaceListResponse:
    rows = db.query(CuratedSpace).order_by(CuratedSpace.sort_order.asc()).all()
    return CuratedSpaceListResponse(
        spaces=[
            CuratedSpaceSchema(
                id=s.id,
                title=s.title,
                description=s.description,
                cover_image=s.cover_image,
                file_count=s.file_count,
            )
            for s in rows
        ]
    )


@router.post(
    "/shared-by-you",
    response_model=RecentItemSchema,
    status_code=201,
)
def create_shared_by_you(
    body: SharedByYouCreateRequest,
    db: Session = DbSession,
) -> RecentItemSchema:
    """Persist a file the current user has shared.

    Writes a ``recent_items`` row with ``sharing="Shared"``, which is what
    ``GET /shared-by-you`` projects. If a row with the same id already
    exists (e.g. user re-shares a file), its sharing label is flipped to
    "Shared" and the timestamp is bumped instead of inserting a duplicate.
    """
    user_id = get_current_user_id()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    existing = (
        db.query(RecentItem)
        .filter(RecentItem.user_id == user_id, RecentItem.id == body.id)
        .first()
    )
    if existing is not None:
        existing.sharing = "Shared"
        existing.opened_at = now
        existing.name = body.name
        existing.kind = body.kind
        existing.file_path = body.file_path
        existing.size_bytes = body.size_bytes
        item = existing
    else:
        item = RecentItem(
            id=body.id,
            user_id=user_id,
            name=body.name,
            kind=body.kind,
            sharing="Shared",
            size_bytes=body.size_bytes,
            opened_at=now,
            starred=0,
            file_path=body.file_path,
        )
        db.add(item)
    db.commit()
    db.refresh(item)
    return RecentItemSchema(
        id=item.id,
        name=item.name,
        kind=item.kind,
        sharing=item.sharing,
        size_bytes=item.size_bytes,
        opened_at=item.opened_at,
        starred=bool(item.starred),
        file_path=item.file_path,
    )


@router.get("/shared-by-you", response_model=RecentListResponse)
def list_shared_by_you(db: Session = DbSession) -> RecentListResponse:
    """Files the current user has shared (sharing != "Only you").

    Re-uses the ``recent_items`` projection — that's where ``sharing`` lives
    — so the FE can render the same row shape it already knows. Today the
    only writer of "Shared" is the FE in-memory share flow, so this endpoint
    returns whatever has been seeded or persisted with that label.
    """
    rows = (
        db.query(RecentItem)
        .filter(
            RecentItem.user_id == get_current_user_id(),
            RecentItem.sharing != "Only you",
        )
        .order_by(RecentItem.opened_at.desc())
        .all()
    )
    return RecentListResponse(
        items=[
            RecentItemSchema(
                id=r.id,
                name=r.name,
                kind=r.kind,
                sharing=r.sharing,
                size_bytes=r.size_bytes,
                opened_at=r.opened_at,
                starred=bool(r.starred),
                file_path=r.file_path,
            )
            for r in rows
        ]
    )
