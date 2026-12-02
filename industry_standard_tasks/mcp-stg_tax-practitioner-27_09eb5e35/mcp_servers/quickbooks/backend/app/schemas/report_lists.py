"""Pydantic schemas for the "list" style reports.

Every response carries `company_name`, `title` and a `rows` list, matching the
shape the other report endpoints already return.
"""

from pydantic import BaseModel


class CustomerContactRow(BaseModel):
    """A single customer in the Customer Contact List."""

    id: int
    #: Hierarchical display name, e.g. "Freeman Sporting Goods:55 Twin Lane".
    customer: str
    phone: str | None = None
    email: str | None = None
    #: First/middle/last joined; blank when the customer has no person name.
    full_name: str | None = None
    billing_address: str | None = None
    shipping_address: str | None = None


class CustomerContactListReport(BaseModel):
    """Response schema for the Customer Contact List report."""

    title: str = "Customer Contact List"
    company_name: str
    rows: list[CustomerContactRow] = []


class VendorContactRow(BaseModel):
    """A single vendor in the Vendor Contact List."""

    id: int
    vendor: str
    company: str | None = None
    phone: str | None = None
    email: str | None = None
    full_name: str | None = None
    address: str | None = None
    account_no: str | None = None
    #: Employer identification number, shown as "Tax ID".
    tax_id: str | None = None
    #: "Yes" when the vendor is flagged for 1099 tracking, else blank.
    track_1099: str | None = None


class VendorContactListReport(BaseModel):
    """Response schema for the Vendor Contact List report."""

    title: str = "Vendor Contact List"
    company_name: str
    rows: list[VendorContactRow] = []


class ProductServiceRow(BaseModel):
    """A single item in the Product/Service List."""

    id: int
    product_service: str
    item_type: str | None = None
    description: str | None = None
    price: float | None = None
    cost: float | None = None
    #: Only inventory items track quantities; None renders blank.
    qty_on_hand: float | None = None


class ProductServiceListReport(BaseModel):
    """Response schema for the Product/Service List report."""

    title: str = "Product/Service List"
    company_name: str
    rows: list[ProductServiceRow] = []


class TermsListRow(BaseModel):
    """A single payment term in the Terms List."""

    id: int
    term: str
    #: "Standard" or "Date driven", from the term's `due_type`.
    term_type: str | None = None
    due_days: int | None = None
    #: Date-driven terms only: the day of the month the balance is due.
    day_of_month: int | None = None
    discount_days: int | None = None
    discount_percent: float | None = None
    #: Date-driven terms only: days before the due date that push it a month out.
    minimum_days_to_pay: int | None = None


class TermsListReport(BaseModel):
    """Response schema for the Terms List report."""

    title: str = "Terms List"
    company_name: str
    rows: list[TermsListRow] = []


class PaymentMethodListRow(BaseModel):
    """A single payment method in the Payment Method List."""

    id: int
    payment_method: str


class PaymentMethodListReport(BaseModel):
    """Response schema for the Payment Method List report."""

    title: str = "Payment Method List"
    company_name: str
    rows: list[PaymentMethodListRow] = []


class InvoiceListRow(BaseModel):
    """A single invoice in the Invoice List report."""

    id: int
    txn_date: str
    txn_type: str = "Invoice"
    txn_number: str | None = None
    customer: str | None = None
    #: The invoice's "memo on statement" field.
    memo: str | None = None
    due_date: str | None = None
    balance: float = 0.0
    total: float = 0.0


class InvoiceListReport(BaseModel):
    """Response schema for the Invoice List report."""

    title: str = "Invoice List"
    company_name: str
    #: Human-readable window, e.g. "January 1-July 30, 2026" or "All Dates".
    period_label: str
    report_period: str
    from_date: str | None = None
    to_date: str | None = None
    rows: list[InvoiceListRow] = []
    total_balance: float = 0.0
    total_amount: float = 0.0


class UnbilledChargeRow(BaseModel):
    """A charge that has not been invoiced to the customer yet."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    memo: str | None = None
    amount: float = 0.0
    balance: float = 0.0


class UnbilledChargesReport(BaseModel):
    """Response schema for the Unbilled charges report."""

    title: str = "Unbilled charges"
    company_name: str
    period_label: str
    report_period: str
    from_date: str | None = None
    to_date: str | None = None
    rows: list[UnbilledChargeRow] = []
    total: float = 0.0
    total_balance: float = 0.0
