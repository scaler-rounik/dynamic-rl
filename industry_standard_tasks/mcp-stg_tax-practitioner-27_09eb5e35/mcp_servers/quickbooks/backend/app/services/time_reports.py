"""Time-tracking reports: time activities by customer, and unbilled time."""

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.employee import Employee
from app.models.item import Item
from app.models.time_activity import TimeActivity
from app.models.vendor import Vendor
from app.schemas.report import TimeActivityRow


def duration_hours(duration: str | None) -> float:
    """`hh:mm` as decimal hours; anything unparseable counts as no time."""
    if not duration:
        return 0.0
    parts = duration.split(":")
    try:
        hours = int(parts[0])
        minutes = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return 0.0
    return hours + minutes / 60


def time_activity_rows(
    db: Session,
    company_id: int,
    from_date: str | None,
    to_date: str | None,
    customer_id: int | None,
    billable_only: bool,
) -> tuple[dict[int, list[TimeActivityRow]], dict[int, float]]:
    """Time entries filed under the customer they were booked to."""
    query = db.query(TimeActivity).filter(TimeActivity.company_id == company_id)
    if from_date:
        query = query.filter(TimeActivity.start_date >= from_date)
    if to_date:
        query = query.filter(TimeActivity.start_date <= to_date)
    if customer_id is not None:
        query = query.filter(TimeActivity.customer_id == customer_id)
    if billable_only:
        query = query.filter(TimeActivity.billable.is_(True))

    activities = query.order_by(
        TimeActivity.start_date.asc(), TimeActivity.id.asc()
    ).all()

    employees: dict[int, str] = {
        row[0]: row[1]
        for row in db.query(Employee.id, Employee.display_name)
        .filter(Employee.company_id == company_id)
        .all()
    }
    vendors: dict[int, str] = {
        row[0]: row[1]
        for row in db.query(Vendor.id, Vendor.display_name)
        .filter(Vendor.company_id == company_id)
        .all()
    }
    # "Category:Item", matching QBO's "Product/Service full name" column.
    services: dict[int, str] = {
        row[0]: f"{row[2]}:{row[1]}" if row[2] else row[1]
        for row in db.query(Item.id, Item.name, Item.category)
        .filter(Item.company_id == company_id)
        .all()
    }

    rows: dict[int, list[TimeActivityRow]] = {}
    amounts: dict[int, float] = {}

    for activity in activities:
        if activity.customer_id is None:
            continue
        hours = duration_hours(activity.duration)
        rate = activity.hourly_rate
        amount = round(hours * rate, 2) if rate is not None else 0.0
        who = (
            employees.get(activity.employee_id)
            if activity.employee_id is not None
            else (
                vendors.get(activity.vendor_id)
                if activity.vendor_id is not None
                else None
            )
        )
        rows.setdefault(activity.customer_id, []).append(
            TimeActivityRow(
                id=activity.id,
                txn_date=activity.start_date,
                activity=services.get(activity.service_id)
                if activity.service_id is not None
                else None,
                employee=who,
                memo=activity.notes,
                duration=activity.duration,
                billable=bool(activity.billable),
                rate=rate,
                amount=amount,
            )
        )
        amounts[activity.customer_id] = round(
            amounts.get(activity.customer_id, 0.0) + amount, 2
        )

    return rows, amounts


def customer_exists(db: Session, company_id: int, customer_id: int) -> bool:
    return (
        db.query(Customer.id)
        .filter(Customer.company_id == company_id, Customer.id == customer_id)
        .first()
        is not None
    )
