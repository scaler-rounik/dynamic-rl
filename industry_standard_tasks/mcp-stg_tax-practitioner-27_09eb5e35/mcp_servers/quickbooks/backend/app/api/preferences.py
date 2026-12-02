"""User preferences API routes."""

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.preferences import UserPreferences
from app.schemas.preferences import PreferencesResponse, PreferencesSave

router = APIRouter(prefix="/preferences", tags=["preferences"])

DEFAULT_COMPANY_ID = 1
DEFAULT_PINNED_IDS = ["accounting", "expenses"]


def _split(value: str | None) -> list[str]:
    return [part for part in (value or "").split(",") if part]


def _get_or_create(db: Session) -> UserPreferences:
    prefs = db.query(UserPreferences).filter(UserPreferences.company_id == DEFAULT_COMPANY_ID).first()
    if not prefs:
        prefs = UserPreferences(
            company_id=DEFAULT_COMPANY_ID,
            pinned_ids=",".join(DEFAULT_PINNED_IDS),
            section_order="",
        )
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


@router.get("", response_model=PreferencesResponse)
def get_preferences(db: Session = DbSession) -> PreferencesResponse:
    """Get user preferences."""
    prefs = _get_or_create(db)
    return PreferencesResponse(
        pinned_ids=_split(prefs.pinned_ids) or DEFAULT_PINNED_IDS,
        section_order=_split(prefs.section_order),
    )


@router.post("", response_model=PreferencesResponse)
def save_preferences(payload: PreferencesSave, db: Session = DbSession) -> PreferencesResponse:
    """Save user preferences."""
    prefs = _get_or_create(db)
    prefs.pinned_ids = ",".join(payload.pinned_ids)
    # Omitted means "leave the order alone"; an empty list clears it.
    if payload.section_order is not None:
        prefs.section_order = ",".join(payload.section_order)
    db.commit()
    db.refresh(prefs)
    return PreferencesResponse(
        pinned_ids=_split(prefs.pinned_ids),
        section_order=_split(prefs.section_order),
    )
