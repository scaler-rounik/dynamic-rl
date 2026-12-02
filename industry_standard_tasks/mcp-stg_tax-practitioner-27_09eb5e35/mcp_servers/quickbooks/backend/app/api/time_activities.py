"""API endpoints for time activities."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.models.time_activity import TimeActivity
from app.schemas.time_activity import (
    TimeActivityCreate,
    TimeActivityListResponse,
    TimeActivityResponse,
)

DEFAULT_COMPANY_ID = 1

router = APIRouter(prefix="/timeactivity", tags=["timeactivity"])


def _to_response(ta: TimeActivity) -> TimeActivityResponse:
    employee_name: str | None = None
    vendor_name: str | None = None
    customer_name: str | None = None
    service_name: str | None = None

    if ta.employee:
        employee_name = ta.employee.display_name
    if ta.vendor:
        vendor_name = ta.vendor.display_name
    if ta.customer:
        customer_name = ta.customer.display_name
    if ta.service:
        service_name = ta.service.name

    return TimeActivityResponse(
        id=ta.id,
        name_type=ta.name_type,
        employee_id=ta.employee_id,
        vendor_id=ta.vendor_id,
        employee_name=employee_name,
        vendor_name=vendor_name,
        customer_id=ta.customer_id,
        customer_name=customer_name,
        service_id=ta.service_id,
        service_name=service_name,
        billable=ta.billable,
        hourly_rate=ta.hourly_rate,
        taxable=ta.taxable,
        start_date=ta.start_date,
        use_start_end_time=ta.use_start_end_time,
        duration=ta.duration,
        start_time=ta.start_time,
        end_time=ta.end_time,
        break_duration=ta.break_duration,
        notes=ta.notes,
        created_at=str(ta.created_at) if ta.created_at else None,
        updated_at=str(ta.updated_at) if ta.updated_at else None,
    )


@router.get("", response_model=TimeActivityListResponse)
def list_time_activities(
    db: Session = DbSession,
) -> TimeActivityListResponse:
    """List all time activities."""
    stmt = (
        select(TimeActivity)
        .options(
            joinedload(TimeActivity.employee),
            joinedload(TimeActivity.vendor),
            joinedload(TimeActivity.customer),
            joinedload(TimeActivity.service),
        )
        .filter(TimeActivity.company_id == DEFAULT_COMPANY_ID)
        .order_by(TimeActivity.start_date.desc())
    )
    results = db.execute(stmt).unique().scalars().all()
    return TimeActivityListResponse(
        time_activities=[_to_response(ta) for ta in results],
        total=len(results),
    )


@router.post("", response_model=TimeActivityResponse, status_code=201)
def create_time_activity(
    body: TimeActivityCreate,
    db: Session = DbSession,
) -> TimeActivityResponse:
    """Create a new time activity."""
    ta = TimeActivity(
        company_id=DEFAULT_COMPANY_ID,
        name_type=body.name_type,
        employee_id=body.employee_id,
        vendor_id=body.vendor_id,
        customer_id=body.customer_id,
        service_id=body.service_id,
        billable=body.billable,
        hourly_rate=body.hourly_rate,
        taxable=body.taxable,
        start_date=body.start_date,
        use_start_end_time=body.use_start_end_time,
        duration=body.duration,
        start_time=body.start_time,
        end_time=body.end_time,
        break_duration=body.break_duration,
        notes=body.notes,
    )
    db.add(ta)
    db.flush()

    # Re-query with relationships loaded
    stmt = (
        select(TimeActivity)
        .options(
            joinedload(TimeActivity.employee),
            joinedload(TimeActivity.vendor),
            joinedload(TimeActivity.customer),
            joinedload(TimeActivity.service),
        )
        .filter(TimeActivity.id == ta.id)
    )
    result = db.execute(stmt).unique().scalars().first()
    if not result:
        raise HTTPException(status_code=500, detail="Failed to create time activity")
    db.commit()
    return _to_response(result)
