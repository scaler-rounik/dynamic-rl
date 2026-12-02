"""Pydantic schemas for Customer endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CustomerBase(BaseModel):
    """Shared fields for customer schemas."""

    display_name: str
    title: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    suffix: str | None = None
    company_name: str | None = None
    email: str | None = None
    phone: str | None = None
    cc_email: str | None = None
    bcc_email: str | None = None
    other_phone: str | None = None
    website: str | None = None
    mobile: str | None = None
    fax: str | None = None
    billing_address: str | None = None
    billing_street1: str | None = None
    billing_street2: str | None = None
    billing_city: str | None = None
    billing_state: str | None = None
    billing_zip: str | None = None
    billing_country: str | None = None
    shipping_address: str | None = None
    shipping_street1: str | None = None
    shipping_street2: str | None = None
    shipping_city: str | None = None
    shipping_state: str | None = None
    shipping_zip: str | None = None
    shipping_country: str | None = None
    shipping_same_as_billing: bool = True
    notes: str | None = None
    check_name: str | None = None
    balance: float = 0.0
    payment_terms: str | None = None
    primary_payment_method: str | None = None
    sales_form_delivery: str | None = None
    language: str = "English"
    credit_limit: float = 0.0
    email_marketing_consent: bool = False
    bill_parent_customer: bool = True
    customer_type: str | None = None
    exemption_details: str | None = None
    is_taxable: bool = True
    default_tax_code: str | None = None
    opening_balance: float = 0.0
    opening_balance_date: str | None = None
    is_active: bool = True
    is_sub_customer: bool = False
    parent_id: int | None = None


class CustomerCreate(CustomerBase):
    """Request body for creating a customer."""

    pass


class CustomerUpdate(BaseModel):
    """Request body for updating a customer (partial)."""

    display_name: str | None = None
    title: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    last_name: str | None = None
    suffix: str | None = None
    company_name: str | None = None
    email: str | None = None
    phone: str | None = None
    cc_email: str | None = None
    bcc_email: str | None = None
    other_phone: str | None = None
    website: str | None = None
    mobile: str | None = None
    fax: str | None = None
    billing_address: str | None = None
    billing_street1: str | None = None
    billing_street2: str | None = None
    billing_city: str | None = None
    billing_state: str | None = None
    billing_zip: str | None = None
    billing_country: str | None = None
    shipping_address: str | None = None
    shipping_street1: str | None = None
    shipping_street2: str | None = None
    shipping_city: str | None = None
    shipping_state: str | None = None
    shipping_zip: str | None = None
    shipping_country: str | None = None
    shipping_same_as_billing: bool | None = None
    notes: str | None = None
    check_name: str | None = None
    balance: float | None = None
    payment_terms: str | None = None
    primary_payment_method: str | None = None
    sales_form_delivery: str | None = None
    language: str | None = None
    credit_limit: float | None = None
    email_marketing_consent: bool | None = None
    bill_parent_customer: bool | None = None
    customer_type: str | None = None
    exemption_details: str | None = None
    is_taxable: bool | None = None
    default_tax_code: str | None = None
    opening_balance: float | None = None
    opening_balance_date: str | None = None
    is_active: bool | None = None
    is_sub_customer: bool | None = None
    parent_id: int | None = None


class CustomerResponse(CustomerBase):
    """Response schema for a single customer."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CustomerList(BaseModel):
    """Response schema for listing customers."""

    customers: list[CustomerResponse]
    total: int
