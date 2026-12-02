"""Pydantic schemas for Vendor endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VendorBase(BaseModel):
    """Shared fields for vendor schemas."""

    display_name: str
    company_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    billing_address_line1: str | None = None
    billing_address_city: str | None = None
    billing_address_state: str | None = None
    billing_address_zip: str | None = None
    billing_address_country: str | None = None
    balance: float = 0.0
    ein: str | None = None
    track_1099: bool = False
    is_active: bool = True

    # Name fields
    title: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    suffix: str | None = None

    # Contact fields
    mobile_number: str | None = None
    fax: str | None = None
    other_phone: str | None = None
    website: str | None = None
    name_to_print_on_checks: str | None = None

    # Address fields
    street_address_1: str | None = None
    street_address_2: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    country: str | None = None

    # Notes
    notes: str | None = None

    # Bill Pay ACH info
    bank_account_number: str | None = None
    routing_number: str | None = None

    # Additional info
    billing_rate: str | None = None
    terms: str | None = None
    account_no: str | None = None
    default_expense_category_id: int | None = None
    opening_balance: str | None = None
    opening_balance_date: str | None = None


class VendorCreate(VendorBase):
    """Request body for creating a vendor."""

    pass


class VendorUpdate(BaseModel):
    """Request body for updating a vendor (partial)."""

    display_name: str | None = None
    company_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    billing_address_line1: str | None = None
    billing_address_city: str | None = None
    billing_address_state: str | None = None
    billing_address_zip: str | None = None
    billing_address_country: str | None = None
    balance: float | None = None
    ein: str | None = None
    track_1099: bool | None = None
    is_active: bool | None = None

    # Name fields
    title: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    suffix: str | None = None

    # Contact fields
    mobile_number: str | None = None
    fax: str | None = None
    other_phone: str | None = None
    website: str | None = None
    name_to_print_on_checks: str | None = None

    # Address fields
    street_address_1: str | None = None
    street_address_2: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    country: str | None = None

    # Notes
    notes: str | None = None

    # Bill Pay ACH info
    bank_account_number: str | None = None
    routing_number: str | None = None

    # Additional info
    billing_rate: str | None = None
    terms: str | None = None
    account_no: str | None = None
    default_expense_category_id: int | None = None
    opening_balance: str | None = None
    opening_balance_date: str | None = None


class VendorResponse(VendorBase):
    """Response schema for a single vendor."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    open_balance: float = 0.0
    open_purchase_orders: int = 0
    po_amount: float = 0.0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class VendorList(BaseModel):
    """Response schema for listing vendors."""

    vendors: list[VendorResponse]
    total: int
