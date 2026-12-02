"""Seed customers and vendors that carry a full postal address.

WHY
---
QuickBooks returns an address as a nested object — `BillAddr: {Id, Line1, City,
CountrySubDivisionCode, PostalCode, Country}` — on every customer and vendor that has one, and
10 of 10 address objects in the captured vendor responses carry it. Our serialisers emit exactly
that shape, but not one of the 29 seeded customers or 26 seeded vendors has a city, so nine
tools could never demonstrate the field: `get_customer`, `search_customers`, `delete_customer`,
`get-vendor`, `search_vendors`, `get_sales_receipt`, `search_sales_receipts`,
`update_sales_receipt`, and the credit-memo/refund-receipt searches that embed a customer.

This ADDS rows; it never edits an existing one. The delivered seed is what other gates and
graders measure against, so changing a row there would move a target every one of them trusts.
Addresses follow the Bay Area pattern the QuickBooks sandbox itself uses (its own company sits
at "123 Sierra Way, San Pablo, CA").
"""

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.vendor import Vendor

# (display_name, company_name, email, phone, line1, city, state, zip)
_CUSTOMERS = [
    ("Bayshore Cafe", "Bayshore Cafe LLC", "hello@bayshorecafe.com", "(650) 555-0142",
     "410 Bayshore Blvd", "Redwood City", "CA", "94063"),
    ("Cornerstone Dental", "Cornerstone Dental Group", "office@cornerstonedental.com",
     "(408) 555-0197", "88 Winchester Ave", "San Jose", "CA", "95128"),
    ("Harbor Point Realty", "Harbor Point Realty Inc", "team@harborpointrealty.com",
     "(415) 555-0118", "2100 Embarcadero", "Oakland", "CA", "94606"),
    ("Willow Creek Vineyard", "Willow Creek Vineyard", "orders@willowcreekvineyard.com",
     "(707) 555-0173", "15 Silverado Trail", "Napa", "CA", "94558"),
]

# (display_name, company_name, line1, city, state, zip)
_VENDORS = [
    ("Delta Office Supply", "Delta Office Supply Co", "755 Industrial Rd", "San Carlos", "CA", "94070"),
    ("Pacific Print Works", "Pacific Print Works", "1220 Folsom St", "San Francisco", "CA", "94103"),
    ("Sierra Landscaping", "Sierra Landscaping", "64 Foothill Expy", "Los Altos", "CA", "94022"),
    ("Granite Bay Utilities", "Granite Bay Utilities", "3001 Douglas Blvd", "Roseville", "CA", "95661"),
]


def seed_mcp_addresses(db: Session, company_id: int) -> int:
    """Add the addressed customers/vendors that are missing. Returns rows inserted.

    Idempotent by display name, so a re-run after `pnpm reset` inserts nothing twice.
    """
    added = 0

    existing_customers = {
        name for (name,) in db.query(Customer.display_name).filter(
            Customer.company_id == company_id).all()
    }
    for display, company, email, phone, line1, city, state, postal in _CUSTOMERS:
        if display in existing_customers:
            continue
        db.add(Customer(
            company_id=company_id, display_name=display, company_name=company,
            email=email, phone=phone,
            billing_address=line1, billing_city=city, billing_state=state,
            billing_zip=postal, billing_country="USA",
            shipping_address=line1, shipping_city=city, shipping_state=state,
            shipping_zip=postal, shipping_country="USA",
            shipping_same_as_billing=True,
        ))
        added += 1

    existing_vendors = {
        name for (name,) in db.query(Vendor.display_name).filter(
            Vendor.company_id == company_id).all()
    }
    for display, company, line1, city, state, postal in _VENDORS:
        if display in existing_vendors:
            continue
        db.add(Vendor(
            company_id=company_id, display_name=display, company_name=company,
            address=line1,
            billing_address_city=city, billing_address_state=state,
            billing_address_zip=postal, billing_address_country="USA",
            city=city, state=state, zip_code=postal, country="USA",
        ))
        added += 1

    return added
