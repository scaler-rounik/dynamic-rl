"""Pydantic schemas for Sales Overview endpoints."""

from pydantic import BaseModel


class ActionFavoriteItem(BaseModel):
    """A single favorite action item."""

    action_id: str
    sort_order: int


class FavoritesResponse(BaseModel):
    """Response for GET /sales/overview/favorites."""

    favorites: list[str]  # ordered list of action_ids


class SaveFavoritesRequest(BaseModel):
    """Request body for POST /sales/overview/favorites."""

    favorites: list[str]  # ordered list of action_ids


class IncomeDataPoint(BaseModel):
    """A single data point for the income over time chart."""

    date: str
    amount: float


class FunnelData(BaseModel):
    """Sales funnel summary data."""

    not_paid_amount: float
    overdue_invoices_amount: float
    paid_amount: float
    paid_count: int
    deposited_amount: float
    deposited_count: int


class IncomeOverTimeResponse(BaseModel):
    """Income over time chart data."""

    total: float
    label: str
    comparison_amount: float
    comparison_period: str
    comparison_positive: bool
    data_points: list[IncomeDataPoint]
    duration: str


class SalesOverviewResponse(BaseModel):
    """Full sales overview payload."""

    funnel: FunnelData
    income_over_time: IncomeOverTimeResponse
    overdue_amount: float
    overdue_count: int
