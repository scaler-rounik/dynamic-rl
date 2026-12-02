"""Pydantic schemas for the dashboard and economic-nexus endpoints."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel

FilingFrequencyLiteral = Literal[
    "monthly",
    "quarterly",
    "annually",
    "semi_annual",
    "fiscal_annual",
    "quarterly_prepay",
    "bimonthly",
]


class AutofileNoticeSchema(BaseModel):
    """Copy for the red-bordered AutoFile pending notice."""

    skipped_period: str  # e.g. "June 2026"
    processing_period: str  # e.g. "July 2026"
    processing_after: date  # e.g. 2026-07-31


class AutofileStateSchema(BaseModel):
    state_code: str
    state_name: str
    enrollment_status: Literal["not_enrolled", "pending", "active"]


class CollectingStateSchema(BaseModel):
    state_code: str
    state_name: str
    next_filing_due: Optional[date]
    filing_frequency: Optional[FilingFrequencyLiteral]
    actual_collected: float
    warning: bool
    # Fields backing the hover popover on the tile's status icon.
    gross_sales: float
    expected_due: float


class ExpectedStateSchema(BaseModel):
    state_code: str
    state_name: str
    next_filing_due: Optional[date]
    filing_frequency: Optional[FilingFrequencyLiteral]
    expected_due: float
    # Popover fields (expected tile: actual collected is 0).
    gross_sales: float
    actual_collected: float


class SummarySchema(BaseModel):
    year: int
    gross_sales: float
    taxed_sales: float
    sales_tax_collected: float


class TodoItemSchema(BaseModel):
    kind: str  # "register" | "file"
    state_code: str
    state_name: str
    title: str
    href: str
    due_by: Optional[date] = None


class TodosSchema(BaseModel):
    count: int
    items: list[TodoItemSchema] = []


class DashboardResponse(BaseModel):
    autofile_notice: Optional[AutofileNoticeSchema]
    autofile_states: list[AutofileStateSchema]
    collecting_states: list[CollectingStateSchema]
    expected_states: list[ExpectedStateSchema]
    summary: SummarySchema
    todos: TodosSchema


class EconomicNexusStateSchema(BaseModel):
    state_code: str
    state_name: str
    status: Literal["met", "approaching"]
    description: str
    sales_amount: float
    threshold_amount: float
    transaction_count: int
    threshold_count: Optional[int]
    lookback_label: str
    current_period_label: str


class EconomicNexusResponse(BaseModel):
    last_updated_at: datetime
    states_met: list[EconomicNexusStateSchema]
    states_approaching: list[EconomicNexusStateSchema]
