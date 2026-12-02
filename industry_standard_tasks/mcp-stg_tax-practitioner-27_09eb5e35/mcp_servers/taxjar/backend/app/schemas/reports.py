"""Schemas for the Detailed Sales Tax Analysis report (/reports/detailed_analysis)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class NexusRow(BaseModel):
    """One 'States with nexus' row."""

    state_code: str
    state_name: str
    nexus_established: Optional[str] = Field(
        None, description="ISO date nexus was established; null → 'Unknown Date'."
    )
    tax_source: Optional[Literal["origin", "destination", "modified_origin"]] = None
    shipping_taxable: bool = False
    total_sales: float
    item_subtotal: float
    shipping_handling: float
    actual_taxed: float
    actual_collected: float
    expected_taxable: float
    expected_due: float
    difference: float
    over_under: Literal["over", "under", "none"]
    remit: Literal["actual", "expected"] = Field(
        "actual", description="Which of actual/expected is greater — shown bold."
    )


class NoNexusRow(BaseModel):
    """One 'States without nexus' row (e.g. International)."""

    state_code: str
    state_name: str
    tax_source: Optional[Literal["origin", "destination", "modified_origin"]] = None
    shipping_taxable: bool = False
    total_sales: float
    item_subtotal: float
    shipping_handling: float
    actual_taxed: float
    actual_collected: float


class ReportTotals(BaseModel):
    total_sales: float
    actual_taxed: float
    actual_collected: float
    expected_taxable: float
    expected_due: float


class DetailedAnalysisResponse(BaseModel):
    start: str
    end: str
    has_data: bool
    states_with_nexus: list[NexusRow]
    states_without_nexus: list[NoNexusRow]
    totals: ReportTotals
