"""Customer statement schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StatementType = Literal["Balance Forward", "Open Item", "Transaction Statement"]
StatementStatus = Literal["Saved", "Sent"]


class StatementRecipient(BaseModel):
    """One selected customer on the Create Statements screen."""

    customer_id: int
    email: str | None = None


class StatementCreate(BaseModel):
    """Request body for generating statements for one or more customers."""

    statement_type: StatementType = "Balance Forward"
    statement_date: str
    start_date: str
    end_date: str
    recipients: list[StatementRecipient] = Field(min_length=1)
    # True when saved via "Save and send".
    send: bool = False


class StatementResponse(BaseModel):
    """A generated statement."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    customer_name: str | None = None
    statement_type: StatementType
    statement_date: str
    start_date: str
    end_date: str
    email: str | None = None
    balance: float
    status: StatementStatus
    created_at: datetime | None = None


class StatementList(BaseModel):
    statements: list[StatementResponse]
    total: int


class StatementCandidate(BaseModel):
    """A customer eligible for a statement, with the balance to show."""

    customer_id: int
    display_name: str
    email: str | None = None
    balance: float


class StatementCandidateList(BaseModel):
    """Recipients table payload for the Create Statements screen."""

    candidates: list[StatementCandidate]
    total_balance: float
    customer_count: int
