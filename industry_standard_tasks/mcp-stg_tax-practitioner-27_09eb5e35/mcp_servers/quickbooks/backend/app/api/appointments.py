"""API endpoints for appointments."""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.models.appointment import Appointment
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentListResponse,
    AppointmentResponse,
)

DEFAULT_COMPANY_ID = 1

router = APIRouter(prefix="/appointments", tags=["appointments"])


def _add_minutes_to_time(time: str, minutes: int) -> str:
    """Add minutes to a 12-hour time string, e.g. '10:15 AM' + 30 -> '10:45 AM'."""
    parts = time.split(" ")
    ampm = parts[1] if len(parts) > 1 else "AM"
    h, m = map(int, parts[0].split(":"))
    hours24 = (h % 12) + (12 if ampm == "PM" else 0)
    total = hours24 * 60 + m + minutes
    nh24 = (total // 60) % 24
    nh12 = nh24 % 12 or 12
    nm = total % 60
    new_ampm = "PM" if nh24 >= 12 else "AM"
    return f"{nh12}:{nm:02d} {new_ampm}"


def _to_response(appt: Appointment) -> AppointmentResponse:
    customer_name: str | None = None
    if appt.customer:
        customer_name = appt.customer.display_name
    return AppointmentResponse(
        id=appt.id,
        customer_id=appt.customer_id,
        customer_name=customer_name,
        first_name=appt.first_name,
        last_name=appt.last_name,
        email=appt.email,
        appointment_date=appt.appointment_date,
        start_time=appt.start_time,
        end_time=appt.end_time,
        timezone=appt.timezone,
        street_address=appt.street_address,
        street_address2=appt.street_address2,
        city=appt.city,
        state=appt.state,
        postal_code=appt.postal_code,
        description=appt.description,
        created_at=str(appt.created_at) if appt.created_at else None,
        updated_at=str(appt.updated_at) if appt.updated_at else None,
    )


@router.get("", response_model=AppointmentListResponse)
def list_appointments(
    db: Session = DbSession,
    tab: str = Query(default="upcoming"),
    customer_name: str = Query(default=""),
    date_range: str = Query(default="All appointments"),
    from_date: str = Query(default=""),
    to_date: str = Query(default=""),
) -> AppointmentListResponse:
    """List appointments with optional filters."""
    now = datetime.now()
    today = now.date()
    today_str = today.isoformat()

    stmt = (
        select(Appointment)
        .options(joinedload(Appointment.customer))
        .filter(Appointment.company_id == DEFAULT_COMPANY_ID)
    )

    # Tab filter: upcoming vs past (time-aware for today's appointments)
    if tab == "upcoming":
        stmt = stmt.filter(Appointment.appointment_date >= today_str)
        stmt = stmt.order_by(Appointment.appointment_date.asc(), Appointment.start_time.asc())
    else:
        # Past includes all before today + today's appointments whose end_time has passed
        stmt = stmt.filter(Appointment.appointment_date <= today_str)
        stmt = stmt.order_by(Appointment.appointment_date.desc(), Appointment.start_time.asc())

    # Date range filter
    if date_range == "Today":
        stmt = stmt.filter(Appointment.appointment_date == today_str)
    elif date_range == "This week":
        start_of_week = today - timedelta(days=today.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        stmt = stmt.filter(
            Appointment.appointment_date >= start_of_week.isoformat(),
            Appointment.appointment_date <= end_of_week.isoformat(),
        )
    elif date_range == "This month":
        start_of_month = today.replace(day=1)
        if today.month == 12:
            end_of_month = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_of_month = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
        stmt = stmt.filter(
            Appointment.appointment_date >= start_of_month.isoformat(),
            Appointment.appointment_date <= end_of_month.isoformat(),
        )
    elif date_range == "Custom":
        if from_date:
            stmt = stmt.filter(Appointment.appointment_date >= from_date)
        if to_date:
            stmt = stmt.filter(Appointment.appointment_date <= to_date)

    results = list(db.execute(stmt).unique().scalars().all())

    # Time-based filter for today's appointments
    def _parse_time(t: str) -> datetime:
        """Parse time string like '10:45 AM' to a datetime for comparison."""
        for fmt in ("%I:%M %p", "%H:%M"):
            try:
                return datetime.strptime(t, fmt)
            except ValueError:
                continue
        return datetime.min

    now_time = now.time()
    if tab == "upcoming":
        # Exclude today's appointments whose end_time has already passed
        results = [
            a for a in results
            if a.appointment_date != today_str
            or _parse_time(a.end_time).time() >= now_time
        ]
    else:
        # For past, only include today's appointments whose end_time has passed
        results = [
            a for a in results
            if a.appointment_date != today_str
            or _parse_time(a.end_time).time() < now_time
        ]

    # Customer name filter (case-insensitive, applied in Python for flexibility)
    if customer_name:
        lower = customer_name.lower()
        results = [
            a for a in results
            if (a.customer and lower in a.customer.display_name.lower())
            or (a.first_name and lower in a.first_name.lower())
            or (a.last_name and lower in a.last_name.lower())
        ]

    return AppointmentListResponse(
        appointments=[_to_response(a) for a in results],
        total=len(results),
    )


@router.post("", response_model=AppointmentResponse, status_code=201)
def create_appointment(payload: AppointmentCreate, db: Session = DbSession) -> AppointmentResponse:
    end_time = payload.end_time or _add_minutes_to_time(payload.start_time, 30)

    appt = Appointment(
        company_id=DEFAULT_COMPANY_ID,
        customer_id=payload.customer_id,
        first_name=payload.first_name,
        last_name=payload.last_name,
        email=payload.email,
        appointment_date=payload.appointment_date,
        start_time=payload.start_time,
        end_time=end_time,
        timezone=payload.timezone,
        street_address=payload.street_address,
        street_address2=payload.street_address2,
        city=payload.city,
        state=payload.state,
        postal_code=payload.postal_code,
        description=payload.description,
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    db.refresh(appt, ["customer"])

    return _to_response(appt)


@router.delete("/{appointment_id}", status_code=204)
def delete_appointment(appointment_id: int, db: Session = DbSession) -> None:
    """Cancel / delete an appointment."""
    appt = db.query(Appointment).filter_by(id=appointment_id, company_id=DEFAULT_COMPANY_ID).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    db.delete(appt)
    db.commit()
