"""Pydantic schemas for Employee endpoints."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, field_validator

#: Youngest age an employee may be recorded as (US federal minimum working age).
MIN_EMPLOYEE_AGE = 14


def _validate_birth_date(value: str | None) -> str | None:
    """Reject future dates and anyone younger than the minimum working age.

    Birth dates arrive as MM/DD/YYYY from the client; unrecognised formats pass
    through untouched so this never blocks an unrelated partial update.
    """
    if not value:
        return value
    try:
        parsed = datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError:
        return value
    today = date.today()
    if parsed > today:
        raise ValueError("Birth date must be in the past.")
    age = today.year - parsed.year - ((today.month, today.day) < (parsed.month, parsed.day))
    if age < MIN_EMPLOYEE_AGE:
        raise ValueError(f"Employee must be at least {MIN_EMPLOYEE_AGE} years old.")
    return value


class EmployeeCreate(BaseModel):
    """Schema for creating a new employee."""

    display_name: str
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    phone: str | None = None
    status: str | None = "active"
    hire_date: str | None = None
    notes: str | None = None


class EmployeeUpdate(BaseModel):
    """Schema for partially updating an employee."""

    display_name: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    phone: str | None = None
    preferred_first_name: str | None = None
    title: str | None = None
    home_phone: str | None = None
    work_phone: str | None = None
    mobile_phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    mailing_address_same: bool | None = None
    mailing_address: str | None = None
    mailing_city: str | None = None
    mailing_state: str | None = None
    mailing_zip: str | None = None
    birth_date: str | None = None
    gender: str | None = None
    ssn: str | None = None
    status: str | None = None
    hire_date: str | None = None
    termination_date: str | None = None
    manager: str | None = None
    department: str | None = None
    job_title: str | None = None
    employee_id_number: str | None = None
    name_to_print_on_checks: str | None = None
    billing_rate: float | None = None
    billable_by_default: bool | None = None
    notes: str | None = None

    _validate_birth_date = field_validator("birth_date")(_validate_birth_date)


class EmployeeResponse(BaseModel):
    """Response schema for a single employee."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    display_name: str
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    phone: str | None = None
    preferred_first_name: str | None = None
    title: str | None = None
    home_phone: str | None = None
    work_phone: str | None = None
    mobile_phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    mailing_address_same: bool = True
    mailing_address: str | None = None
    mailing_city: str | None = None
    mailing_state: str | None = None
    mailing_zip: str | None = None
    birth_date: str | None = None
    gender: str | None = None
    ssn: str | None = None
    status: str | None = None
    hire_date: str | None = None
    termination_date: str | None = None
    manager: str | None = None
    department: str | None = None
    job_title: str | None = None
    employee_id_number: str | None = None
    name_to_print_on_checks: str | None = None
    billing_rate: float | None = None
    billable_by_default: bool = False
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EmployeeList(BaseModel):
    """Response schema for listing employees."""

    employees: list[EmployeeResponse]
    total: int
