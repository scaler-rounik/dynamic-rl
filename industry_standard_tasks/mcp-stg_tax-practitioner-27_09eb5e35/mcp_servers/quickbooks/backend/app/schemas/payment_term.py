"""Payment term schemas."""

from datetime import datetime

from pydantic import BaseModel


class PaymentTermBase(BaseModel):
    name: str
    due_type: str = "fixed"
    due_days: int | None = None
    day_of_month: int | None = None
    days_of_due_date: int | None = None
    discount_days: int | None = None
    discount_percent: float | None = None


class PaymentTermCreate(PaymentTermBase):
    pass


class PaymentTermResponse(PaymentTermBase):
    id: int
    company_id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PaymentTermList(BaseModel):
    terms: list[PaymentTermResponse]
    total: int
