"""Pydantic schemas for Item (product/service) endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ItemBase(BaseModel):
    """Shared fields for item schemas."""

    name: str
    sku: str | None = None
    item_type: str
    description: str | None = None
    sales_price: float | None = None
    cost: float | None = None
    income_account_id: int | None = None
    expense_account_id: int | None = None
    asset_account_id: int | None = None
    qty_on_hand: float | None = None
    reorder_point: float | None = None
    purchase_description: str | None = None
    category: str | None = None
    taxable: bool | None = True
    is_active: bool = True


class ItemCreate(ItemBase):
    """Request body for creating an item."""

    income_account_name: str | None = None
    expense_account_name: str | None = None
    asset_account_name: str | None = None


class ItemUpdate(BaseModel):
    """Request body for updating an item (partial)."""

    name: str | None = None
    sku: str | None = None
    item_type: str | None = None
    description: str | None = None
    sales_price: float | None = None
    cost: float | None = None
    income_account_id: int | None = None
    expense_account_id: int | None = None
    asset_account_id: int | None = None
    qty_on_hand: float | None = None
    reorder_point: float | None = None
    purchase_description: str | None = None
    category: str | None = None
    taxable: bool | None = None
    is_active: bool | None = None
    income_account_name: str | None = None
    expense_account_name: str | None = None
    asset_account_name: str | None = None


class ItemResponse(ItemBase):
    """Response schema for a single item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    income_account_name: str | None = None
    expense_account_name: str | None = None
    asset_account_name: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ItemList(BaseModel):
    """Response schema for listing items."""

    items: list[ItemResponse]
    total: int
