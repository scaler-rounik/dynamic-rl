"""Employee directory search for invitee picker."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.models.user import User
from app.schemas.employee import EmployeeRead

router = APIRouter(prefix="/v1/employees", tags=["employees"])

_PALETTE = [
    "#007c7c", "#b36200", "#1a73e8", "#c41d4d", "#5e4fa2",
    "#2d8a3e", "#d97706", "#6d28d9", "#0891b2", "#be185d",
]


def _fallback_color(name: str) -> str:
    seed = sum(ord(c) for c in name) if name else 0
    return _PALETTE[seed % len(_PALETTE)]


@router.get("", response_model=list[EmployeeRead])
def search_employees(
    q: str = Query(default="", description="search query — name or email substring"),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[EmployeeRead]:
    stmt = select(User).where(
        User.id != settings.current_user_id,
        User.deleted_at.is_(None),
    )
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                User.display_name.ilike(like),
                User.email.ilike(like),
                User.first_name.ilike(like),
                User.last_name.ilike(like),
            )
        )
    stmt = stmt.order_by(User.display_name.asc()).limit(limit)
    rows = list(db.execute(stmt).scalars())
    return [
        EmployeeRead(
            id=u.id,
            name=u.display_name,
            email=u.email,
            avatarInitial=(u.first_name or u.display_name or "?")[0].upper(),
            avatarColor=u.avatar_initials_color or _fallback_color(u.display_name),
        )
        for u in rows
    ]
