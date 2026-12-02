"""Persistence layer for the summaries API."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.summary import Summary, SummarySection
from app.models.user import User
from app.schemas.summaries import SummaryDetailRead, SummaryListResponse, SummaryRead, SummarySectionRead


def list_summaries(
    db: Session,
    host_id: int,
    in_trash: bool = False,
    search: str = "",
    from_date: str = "",
    to_date: str = "",
    page_size: int = 30,
) -> SummaryListResponse:
    stmt = (
        select(Summary, User.email)
        .join(User, User.id == Summary.host_id)
        .where(Summary.host_id == host_id)
        .where(Summary.deleted_at.is_(None))
        .where(Summary.in_trash == (1 if in_trash else 0))
    )

    # Note: search filtering is done in Python below so that the displayed
    # meeting ID (derived from meeting_uuid via the same digits-only,
    # left-padded-to-11 logic the frontend uses) can be matched.

    if from_date:
        try:
            from datetime import datetime
            mm, dd, yyyy = from_date.split("/")
            from_dt = datetime(int(yyyy), int(mm), int(dd), 0, 0, 0)
            stmt = stmt.where(Summary.created_at >= from_dt)
        except (ValueError, AttributeError):
            pass

    if to_date:
        try:
            from datetime import datetime
            mm, dd, yyyy = to_date.split("/")
            to_dt = datetime(int(yyyy), int(mm), int(dd), 23, 59, 59)
            stmt = stmt.where(Summary.created_at <= to_dt)
        except (ValueError, AttributeError):
            pass

    stmt = stmt.order_by(Summary.created_at.desc())
    rows = db.execute(stmt).all()

    if search:
        search_lower = search.lower()
        search_digits = "".join(ch for ch in search if ch.isdigit())
        filtered = []
        for summary, host_email in rows:
            topic_match = (summary.topic or "").lower().find(search_lower) >= 0
            id_match = False
            if search_digits and summary.meeting_uuid:
                uuid_digits = "".join(ch for ch in summary.meeting_uuid if ch.isdigit())
                # Mirror the frontend's formatMeetingId logic: pad with '0' to
                # 11 chars, then take the first 11.
                display_digits = (uuid_digits + "00000000000")[:11]
                id_match = search_digits in display_digits
            if topic_match or id_match:
                filtered.append((summary, host_email))
        rows = filtered

    items: list[SummaryRead] = []
    for summary, host_email in rows:
        items.append(
            SummaryRead(
                id=summary.id,
                topic=summary.topic,
                meeting_uuid=summary.meeting_uuid,
                host_email=host_email,
                created_at=summary.created_at,
                in_trash=summary.in_trash,
                trashed_at=summary.trashed_at,
            )
        )

    return SummaryListResponse(
        summaries=items,
        total_records=len(items),
        page_size=page_size,
        next_page_token=None,
    )


def get_summary(db: Session, summary_id: int, host_id: int) -> SummaryDetailRead | None:
    row = db.execute(
        select(Summary, User.email, User.display_name)
        .join(User, User.id == Summary.host_id)
        .where(Summary.id == summary_id)
        .where(Summary.host_id == host_id)
        .where(Summary.deleted_at.is_(None))
    ).first()

    if row is None:
        return None

    summary, host_email, host_display_name = row

    sections_rows = db.execute(
        select(SummarySection)
        .where(SummarySection.summary_id == summary_id)
        .order_by(SummarySection.order_index)
    ).scalars().all()

    sections = [
        SummarySectionRead(
            id=sec.id,
            section_type=sec.section_type,
            title=sec.title,
            body=sec.body,
            order_index=sec.order_index,
        )
        for sec in sections_rows
    ]

    return SummaryDetailRead(
        id=summary.id,
        topic=summary.topic,
        meeting_uuid=summary.meeting_uuid,
        host_email=host_email,
        host_display_name=host_display_name,
        template=summary.template,
        started_at=summary.started_at,
        duration_seconds=summary.duration_seconds,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        in_trash=summary.in_trash,
        sections=sections,
    )


def update_section(
    db: Session,
    summary_id: int,
    section_id: int,
    host_id: int,
    title: str | None,
    body: str | None,
) -> SummarySectionRead | None:
    """Update a section's title/body and bump the parent summary's updated_at."""
    summary = db.execute(
        select(Summary)
        .where(Summary.id == summary_id)
        .where(Summary.host_id == host_id)
        .where(Summary.deleted_at.is_(None))
    ).scalar_one_or_none()

    if summary is None:
        return None

    section = db.execute(
        select(SummarySection)
        .where(SummarySection.id == section_id)
        .where(SummarySection.summary_id == summary_id)
    ).scalar_one_or_none()

    if section is None:
        return None

    changed = False
    if title is not None and title != section.title:
        section.title = title
        changed = True
    if body is not None and body != section.body:
        section.body = body
        changed = True

    if changed:
        summary.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(section)

    return SummarySectionRead(
        id=section.id,
        section_type=section.section_type,
        title=section.title,
        body=section.body,
        order_index=section.order_index,
    )


def trash_summaries(db: Session, ids: list[int], host_id: int) -> None:
    now = datetime.utcnow()
    rows = db.execute(
        select(Summary)
        .where(Summary.id.in_(ids))
        .where(Summary.host_id == host_id)
        .where(Summary.deleted_at.is_(None))
    ).scalars().all()
    for s in rows:
        s.in_trash = 1
        s.trashed_at = now
    db.commit()


def delete_all_trash(db: Session, host_id: int) -> None:
    now = datetime.utcnow()
    rows = db.execute(
        select(Summary)
        .where(Summary.host_id == host_id)
        .where(Summary.in_trash == 1)
        .where(Summary.deleted_at.is_(None))
    ).scalars().all()
    for s in rows:
        s.deleted_at = now
    db.commit()


def restore_summaries(db: Session, ids: list[int], host_id: int) -> None:
    rows = db.execute(
        select(Summary)
        .where(Summary.id.in_(ids))
        .where(Summary.host_id == host_id)
        .where(Summary.in_trash == 1)
    ).scalars().all()
    for s in rows:
        s.in_trash = 0
        s.trashed_at = None
    db.commit()


def delete_forever(db: Session, ids: list[int], host_id: int) -> None:
    now = datetime.utcnow()
    rows = db.execute(
        select(Summary)
        .where(Summary.id.in_(ids))
        .where(Summary.host_id == host_id)
        .where(Summary.in_trash == 1)
    ).scalars().all()
    for s in rows:
        s.deleted_at = now
    db.commit()
