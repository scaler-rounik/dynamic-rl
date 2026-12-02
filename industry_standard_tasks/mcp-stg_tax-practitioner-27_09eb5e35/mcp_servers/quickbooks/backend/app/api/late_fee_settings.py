"""Late fee settings API routes."""

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.late_fee_setting import LateFeeSetting
from app.schemas.late_fee_setting import LateFeeSettingResponse, LateFeeSettingSave

router = APIRouter(prefix="/late-fee-settings", tags=["late-fee-settings"])

DEFAULT_COMPANY_ID = 1


def _get_or_create(db: Session) -> LateFeeSetting:
    setting = db.query(LateFeeSetting).filter(LateFeeSetting.company_id == DEFAULT_COMPANY_ID).first()
    if not setting:
        setting = LateFeeSetting(company_id=DEFAULT_COMPANY_ID)
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


def _to_response(setting: LateFeeSetting) -> LateFeeSettingResponse:
    return LateFeeSettingResponse(
        enabled=setting.enabled,
        type=setting.fee_type,
        amount=setting.amount,
        rate=setting.rate,
        frequency=setting.frequency,
        grace_period=setting.grace_period,
        apply_sales_tax=setting.apply_sales_tax,
        apply_upfront_flat_fee=setting.apply_upfront_flat_fee,
    )


@router.get("", response_model=LateFeeSettingResponse)
def get_late_fee_settings(db: Session = DbSession) -> LateFeeSettingResponse:
    """Get late fee settings for the current company."""
    setting = _get_or_create(db)
    return _to_response(setting)


@router.post("", response_model=LateFeeSettingResponse)
def save_late_fee_settings(payload: LateFeeSettingSave, db: Session = DbSession) -> LateFeeSettingResponse:
    """Save late fee settings for the current company."""
    setting = _get_or_create(db)
    setting.enabled = payload.enabled
    setting.fee_type = payload.type
    setting.amount = payload.amount
    setting.rate = payload.rate
    setting.frequency = payload.frequency
    setting.grace_period = payload.grace_period
    setting.apply_sales_tax = payload.apply_sales_tax
    setting.apply_upfront_flat_fee = payload.apply_upfront_flat_fee
    db.commit()
    db.refresh(setting)
    return _to_response(setting)
