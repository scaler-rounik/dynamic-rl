"""Employee API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.models.employee import Employee
from app.schemas.employee import (
    EmployeeCreate,
    EmployeeList,
    EmployeeResponse,
    EmployeeUpdate,
)

router = APIRouter(prefix="/employees", tags=["employees"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.get("", response_model=EmployeeList)
def list_employees(
    status: str | None = None,
    db: Session = DbSession,
) -> EmployeeList:
    """List all employees."""
    query = db.query(Employee).filter(Employee.company_id == DEFAULT_COMPANY_ID)

    if status is not None:
        query = query.filter(Employee.status == status)

    employees = query.order_by(Employee.display_name).all()
    return EmployeeList(
        employees=[EmployeeResponse.model_validate(e) for e in employees],
        total=len(employees),
    )


@router.get("/{employee_id}", response_model=EmployeeResponse)
def get_employee(employee_id: int, db: Session = DbSession) -> EmployeeResponse:
    """Get a single employee by ID."""
    employee = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    return EmployeeResponse.model_validate(employee)


@router.post("", response_model=EmployeeResponse, status_code=201)
def create_employee(body: EmployeeCreate, db: Session = DbSession) -> EmployeeResponse:
    """Create a new employee."""
    _get_company(db)
    employee = Employee(company_id=DEFAULT_COMPANY_ID, **body.model_dump())
    db.add(employee)
    db.commit()
    db.refresh(employee)
    return EmployeeResponse.model_validate(employee)


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: int, body: EmployeeUpdate, db: Session = DbSession
) -> EmployeeResponse:
    """Partially update an employee."""
    employee = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    update_data = body.model_dump(exclude_unset=True)
    if "display_name" in update_data:
        if not update_data["display_name"] or not update_data["display_name"].strip():
            raise HTTPException(status_code=400, detail="display_name cannot be empty")
    for field, value in update_data.items():
        setattr(employee, field, value)

    db.commit()
    db.refresh(employee)
    return EmployeeResponse.model_validate(employee)


@router.delete("/{employee_id}")
def delete_employee(employee_id: int, db: Session = DbSession) -> dict[str, bool]:
    """Delete an employee."""
    employee = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    db.delete(employee)
    db.commit()
    return {"ok": True}
