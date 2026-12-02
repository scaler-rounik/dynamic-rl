"""Pydantic schemas for the per-state summary (Sales Tax Report) page."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel

from app.schemas.template import Template


class JurisdictionRow(BaseModel):
    code: str
    name: str
    rate: float  # fraction, e.g. 0.024 = 2.40%
    total_sales: float
    deductions: float
    taxable_sales: float
    tax_amount: float


class DeductionBreakdownItem(BaseModel):
    """One line in the Deductions/Exemptions tooltip breakdown (e.g.
    "Shipping: $12.00", "Government Entity Exempt: $54.00")."""

    label: str
    amount: float


class SummaryTableSchema(BaseModel):
    """Shared top-table shape for the Actual / Expected tabs."""

    gross_sales: float
    marketplace_sales: float
    deductions_exemptions: float
    # Category → amount lines shown inside the Deductions/Exemptions tooltip.
    deductions_breakdown: list[DeductionBreakdownItem] = []
    state_taxable_sales: float
    state_tax: float
    local_taxable_sales: float
    local_tax: float
    jurisdictions: list[JurisdictionRow]
    total_tax: float
    payments_made: float
    due_amount: float  # "Minimum total tax due" / "Expected total tax due"
    due_date: Optional[date]
    # Expected-tab extras (None on the Actual tab).
    excess_tax_collected: Optional[float] = None
    # Structural descriptor driving the per-state renderer. None => FE falls
    # back to the legacy generic layout (back-compat during rollout).
    template: Optional[Template] = None


class VarianceBucket(BaseModel):
    count: int
    amount: float
    plus_tip: int
    # When true, the under-collected bucket is rendered as the "No sales tax
    # charged" variant (X icon + "Sales tax was not collected…"), matching the
    # reference for periods where no tax was collected on the varying txns.
    no_tax_charged: bool = False


class InsightsSchema(BaseModel):
    total_transactions: int
    variance_count: int
    variance_pct: float
    net_variance: float
    over: VarianceBucket
    under: VarianceBucket


class PeriodSchema(BaseModel):
    period: str  # YYYY-MM
    month_label: str  # "May 2026" (monthly) / "NY Q2 2026" (quarterly) / "Year 2026"
    range_label: str  # "May 1 - May 31" / "Jun 1 - Aug 31" / "Jan 1 - Dec 31"
    prev_period: str
    next_period: str


class SummaryResponse(BaseModel):
    state_code: str
    state_name: str
    filing_frequency: Optional[str]
    tax_source: Literal["destination", "origin"]
    shipping_taxable: bool
    period: PeriodSchema
    gross_sales: float
    actual: SummaryTableSchema
    expected: SummaryTableSchema
    insights: InsightsSchema
