"""Routes for the "list" style reports (contact lists, item lists, etc.)."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.item import Item
from app.models.payment_method import PaymentMethod
from app.models.payment_term import PaymentTerm
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.report_lists import (
    CustomerContactListReport,
    CustomerContactRow,
    InvoiceListReport,
    InvoiceListRow,
    PaymentMethodListReport,
    PaymentMethodListRow,
    ProductServiceListReport,
    ProductServiceRow,
    TermsListReport,
    TermsListRow,
    UnbilledChargeRow,
    UnbilledChargesReport,
    VendorContactListReport,
    VendorContactRow,
)
from app.services.customer_reports import format_period

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1
ALL_DATES = "All Dates"

#: Charge types QBO files under "Unbilled charges".
UNBILLED_TXN_TYPES = ("Charge", "Time Charge", "Billable Expense Charge")
#: A charge that became an invoice is no longer unbilled.
BILLED_STATUS = "Converted"

#: `PaymentTerm.due_type` rendered the way QBO labels it in the Terms List.
TERM_TYPE_LABELS = {"fixed": "Standard", "day_of_month": "Date driven"}


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _parse_iso(value: str | None) -> str | None:
    """Return `value` if it is an ISO date, else None."""
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def _period_label(start: str | None, end: str | None) -> str:
    """Human-readable window; an open-ended window covers everything on record."""
    if start and end:
        return format_period(start, end)
    if start:
        return f"From {start}"
    if end:
        return f"Through {end}"
    return ALL_DATES


def _blank_to_none(value: str) -> str | None:
    """Empty strings render as blank cells, so normalise them to None."""
    stripped = value.strip()
    return stripped or None


def _person_name(*parts: str | None) -> str | None:
    """First/middle/last joined with single spaces."""
    return _blank_to_none(" ".join(p.strip() for p in parts if p and p.strip()))


def _join_address(
    street1: str | None,
    street2: str | None,
    city: str | None,
    state: str | None,
    zip_code: str | None,
) -> str | None:
    """Single-line address, e.g. "15 Main St., Palo Alto, CA 94303"."""
    region = " ".join(p.strip() for p in (state, zip_code) if p and p.strip())
    segments = [street1, street2, city, region or None]
    return _blank_to_none(", ".join(s.strip() for s in segments if s and s.strip()))


def _customer_full_names(db: Session) -> dict[int, str]:
    """Customer id -> hierarchical name, e.g. "Freeman Sporting Goods:55 Twin Lane"."""
    customers = (
        db.query(Customer).filter(Customer.company_id == DEFAULT_COMPANY_ID).all()
    )
    by_id = {c.id: c for c in customers}

    def full_name(customer: Customer) -> str:
        parts: list[str] = []
        current: Customer | None = customer
        depth = 0
        while current and depth < 10:
            parts.insert(0, current.display_name)
            current = by_id.get(current.parent_id) if current.parent_id else None
            depth += 1
        return ":".join(parts)

    return {c.id: full_name(c) for c in customers}


@router.get("/customer-contact-list", response_model=CustomerContactListReport)
def get_customer_contact_list(db: Session = DbSession) -> CustomerContactListReport:
    """Every active customer with its contact details."""
    company = _get_company(db)
    names = _customer_full_names(db)
    customers = (
        db.query(Customer)
        .filter(
            Customer.company_id == DEFAULT_COMPANY_ID,
            Customer.is_active.is_(True),
        )
        .all()
    )

    rows = [
        CustomerContactRow(
            id=c.id,
            customer=names.get(c.id, c.display_name),
            phone=_blank_to_none(c.phone or ""),
            email=_blank_to_none(c.email or ""),
            full_name=_person_name(c.first_name, c.middle_name, c.last_name),
            billing_address=_blank_to_none(c.billing_address or "")
            or _join_address(
                c.billing_street1,
                c.billing_street2,
                c.billing_city,
                c.billing_state,
                c.billing_zip,
            ),
            shipping_address=_blank_to_none(c.shipping_address or "")
            or _join_address(
                c.shipping_street1,
                c.shipping_street2,
                c.shipping_city,
                c.shipping_state,
                c.shipping_zip,
            ),
        )
        for c in customers
    ]
    rows.sort(key=lambda r: r.customer.lower())

    return CustomerContactListReport(company_name=company.name, rows=rows)


@router.get("/vendor-contact-list", response_model=VendorContactListReport)
def get_vendor_contact_list(db: Session = DbSession) -> VendorContactListReport:
    """Every active vendor with its contact details."""
    company = _get_company(db)
    vendors = (
        db.query(Vendor)
        .filter(Vendor.company_id == DEFAULT_COMPANY_ID, Vendor.is_active.is_(True))
        .order_by(Vendor.display_name.asc())
        .all()
    )

    rows = [
        VendorContactRow(
            id=v.id,
            vendor=v.display_name,
            company=_blank_to_none(v.company_name or ""),
            phone=_blank_to_none(v.phone or ""),
            email=_blank_to_none(v.email or ""),
            full_name=_person_name(v.first_name, v.middle_name, v.last_name),
            address=_blank_to_none(v.address or "")
            or _join_address(
                v.street_address_1,
                v.street_address_2,
                v.city,
                v.state,
                v.zip_code,
            ),
            account_no=_blank_to_none(v.account_no or ""),
            tax_id=_blank_to_none(v.ein or ""),
            # QBO leaves the cell blank rather than printing "No".
            track_1099="Yes" if v.track_1099 else None,
        )
        for v in vendors
    ]

    return VendorContactListReport(company_name=company.name, rows=rows)


@router.get("/product-service-list", response_model=ProductServiceListReport)
def get_product_service_list(db: Session = DbSession) -> ProductServiceListReport:
    """Every active product and service, with its pricing and stock level."""
    company = _get_company(db)
    items = (
        db.query(Item)
        .filter(Item.company_id == DEFAULT_COMPANY_ID, Item.is_active.is_(True))
        .order_by(Item.name.asc())
        .all()
    )

    rows = [
        ProductServiceRow(
            id=item.id,
            product_service=item.name,
            item_type=item.item_type,
            description=_blank_to_none(item.description or ""),
            price=item.sales_price,
            cost=item.cost,
            qty_on_hand=item.qty_on_hand,
        )
        for item in items
    ]

    return ProductServiceListReport(company_name=company.name, rows=rows)


@router.get("/terms-list", response_model=TermsListReport)
def get_terms_list(db: Session = DbSession) -> TermsListReport:
    """Every active payment term with its due and discount settings."""
    company = _get_company(db)
    terms = (
        db.query(PaymentTerm)
        .filter(
            PaymentTerm.company_id == DEFAULT_COMPANY_ID,
            PaymentTerm.is_active.is_(True),
        )
        .order_by(PaymentTerm.name.asc())
        .all()
    )

    rows = [
        TermsListRow(
            id=t.id,
            term=t.name,
            term_type=TERM_TYPE_LABELS.get(t.due_type),
            due_days=t.due_days,
            day_of_month=t.day_of_month,
            discount_days=t.discount_days,
            discount_percent=t.discount_percent,
            minimum_days_to_pay=t.days_of_due_date,
        )
        for t in terms
    ]

    return TermsListReport(company_name=company.name, rows=rows)


@router.get("/payment-method-list", response_model=PaymentMethodListReport)
def get_payment_method_list(db: Session = DbSession) -> PaymentMethodListReport:
    """Every active payment method."""
    company = _get_company(db)
    methods = (
        db.query(PaymentMethod)
        .filter(
            PaymentMethod.company_id == DEFAULT_COMPANY_ID,
            PaymentMethod.is_active.is_(True),
        )
        .order_by(PaymentMethod.name.asc())
        .all()
    )

    rows = [
        PaymentMethodListRow(id=m.id, payment_method=m.name)
        for m in methods
    ]

    return PaymentMethodListReport(company_name=company.name, rows=rows)


@router.get("/invoice-list", response_model=InvoiceListReport)
def get_invoice_list(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = ALL_DATES,
    db: Session = DbSession,
) -> InvoiceListReport:
    """Every invoice in the window, with its balance and total."""
    company = _get_company(db)
    start = _parse_iso(from_date)
    end = _parse_iso(to_date)
    names = _customer_full_names(db)

    query = db.query(Invoice).filter(Invoice.company_id == DEFAULT_COMPANY_ID)
    if start:
        query = query.filter(Invoice.invoice_date >= start)
    if end:
        query = query.filter(Invoice.invoice_date <= end)
    invoices = query.order_by(
        Invoice.invoice_date.asc(), Invoice.invoice_number.asc()
    ).all()

    rows: list[InvoiceListRow] = []
    total_balance = 0.0
    total_amount = 0.0
    for inv in invoices:
        customer = inv.customer_name
        if not customer and inv.customer_id:
            customer = names.get(inv.customer_id)
        rows.append(
            InvoiceListRow(
                id=inv.id,
                txn_date=inv.invoice_date,
                txn_type="Invoice",
                txn_number=_blank_to_none(inv.invoice_number or ""),
                customer=_blank_to_none(customer or ""),
                memo=_blank_to_none(inv.memo_on_statement or ""),
                due_date=_blank_to_none(inv.due_date or ""),
                balance=inv.balance_due,
                total=inv.total,
            )
        )
        total_balance += inv.balance_due
        total_amount += inv.total

    return InvoiceListReport(
        company_name=company.name,
        period_label=_period_label(start, end),
        report_period=report_period,
        from_date=start,
        to_date=end,
        rows=rows,
        total_balance=total_balance,
        total_amount=total_amount,
    )


@router.get("/unbilled-charges", response_model=UnbilledChargesReport)
def get_unbilled_charges(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = ALL_DATES,
    db: Session = DbSession,
) -> UnbilledChargesReport:
    """Delayed and billable charges that have not been invoiced yet."""
    company = _get_company(db)
    start = _parse_iso(from_date)
    end = _parse_iso(to_date)

    query = db.query(Transaction).filter(
        Transaction.company_id == DEFAULT_COMPANY_ID,
        Transaction.txn_type.in_(UNBILLED_TXN_TYPES),
    )
    if start:
        query = query.filter(Transaction.txn_date >= start)
    if end:
        query = query.filter(Transaction.txn_date <= end)
    charges = query.order_by(Transaction.txn_date.asc(), Transaction.id.asc()).all()

    rows: list[UnbilledChargeRow] = []
    total = 0.0
    total_balance = 0.0
    for txn in charges:
        if txn.status == BILLED_STATUS:
            continue
        rows.append(
            UnbilledChargeRow(
                id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=_blank_to_none(txn.txn_number or ""),
                memo=_blank_to_none(txn.memo or ""),
                amount=txn.total,
                balance=txn.balance_due,
            )
        )
        total += txn.total
        total_balance += txn.balance_due

    return UnbilledChargesReport(
        company_name=company.name,
        period_label=_period_label(start, end),
        report_period=report_period,
        from_date=start,
        to_date=end,
        rows=rows,
        total=total,
        total_balance=total_balance,
    )
