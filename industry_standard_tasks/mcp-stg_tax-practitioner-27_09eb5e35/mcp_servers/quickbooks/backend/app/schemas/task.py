"""Task schemas."""

from pydantic import BaseModel


class TaskCreate(BaseModel):
    task_name: str
    description: str | None = None
    assign_to: str | None = None
    due_date: str | None = None
    priority: str | None = None
    customer_id: int | None = None


class TaskResponse(BaseModel):
    id: int
    company_id: int
    customer_id: int | None
    task_name: str
    description: str | None
    assign_to: str | None
    due_date: str | None
    priority: str | None

    model_config = {"from_attributes": True}
