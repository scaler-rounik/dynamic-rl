"""Task API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskResponse

router = APIRouter(prefix="/tasks", tags=["tasks"])

DEFAULT_COMPANY_ID = 1


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(body: TaskCreate, db: Session = DbSession) -> TaskResponse:
    """Create a new task."""
    task = Task(company_id=DEFAULT_COMPANY_ID, **body.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(task_id: int, body: TaskCreate, db: Session = DbSession) -> TaskResponse:
    """Update an existing task."""
    task = db.query(Task).filter(Task.id == task_id, Task.company_id == DEFAULT_COMPANY_ID).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    return TaskResponse.model_validate(task)


@router.get("", response_model=list[TaskResponse])
def list_tasks(customer_id: int | None = None, db: Session = DbSession) -> list[TaskResponse]:
    """List tasks, optionally filtered by customer."""
    query = db.query(Task).filter(Task.company_id == DEFAULT_COMPANY_ID)
    if customer_id is not None:
        query = query.filter(Task.customer_id == customer_id)
    tasks = query.order_by(Task.created_at.desc()).all()
    return [TaskResponse.model_validate(t) for t in tasks]
