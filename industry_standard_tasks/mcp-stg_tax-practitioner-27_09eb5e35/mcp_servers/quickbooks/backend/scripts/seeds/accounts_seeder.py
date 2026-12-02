"""Seeders for company, accounts, items, tax rates, payment terms/methods,
terms, customer types, bank routing numbers, categories, and employees.

Extracted from quickbooks_seed.py to keep files under 800 lines.
"""

from __future__ import annotations

from scripts.seeds.quickbooks_seed import (
    DEFAULT_COMPANY_ID,
    load_json,
    parse_money,
)
from sqlalchemy.orm import Session

# ---------------------------------------------------------------------------
# Company
# ---------------------------------------------------------------------------

def seed_company(db: Session) -> int:
    """Create the sample company from JSON. Returns company id."""
    from app.models.company import Company

    existing = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if existing:
        print("    Company already exists, skipping")
        return existing.id

    data = load_json("company.json")
    if not data:
        return DEFAULT_COMPANY_ID

    company = Company(
        id=DEFAULT_COMPANY_ID,
        name=data["name"],
        legal_name=data.get("legal_name", data["name"]),
        industry=data.get("industry"),
        company_type=data.get("company_type"),
        email=data.get("email"),
        phone=data.get("phone"),
        address_line1=data.get("address_line1"),
        city=data.get("city"),
        state=data.get("state"),
        zip_code=data.get("zip_code"),
        country=data.get("country"),
        fiscal_year_start=data.get("fiscal_year_start", "January"),
        is_active=True,
    )
    db.add(company)
    db.flush()
    print(f"    Created company: {company.name}")
    return company.id


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

def seed_accounts(db: Session, company_id: int) -> dict[str, int]:
    """Seed chart of accounts. Returns name -> id mapping."""
    from app.models.account import Account

    existing_count = (
        db.query(Account).filter(Account.company_id == company_id).count()
    )
    if existing_count > 0:
        print(f"    Accounts already seeded ({existing_count}), skipping")
        accounts = (
            db.query(Account).filter(Account.company_id == company_id).all()
        )
        return {a.name: a.id for a in accounts}

    data = load_json("chart_of_accounts.json")
    if not data:
        return {}

    # Use (name, accountType) as key to handle duplicate names across types
    key_to_id: dict[tuple[str, str], int] = {}
    name_to_id: dict[str, int] = {}
    # Track rows with parents for second pass. The reference chart of accounts
    # expresses parentage two ways: `parentAccount` (flat) and the
    # `isSubAccount` + `parentName` + `parentType` triple.
    rows_with_parents: list[dict] = []

    for row in data:
        parent_name = row.get("parentAccount") or (
            row.get("parentName") if row.get("isSubAccount") else None
        )
        account = Account(
            company_id=company_id,
            name=row["name"],
            account_type=row["accountType"],
            detail_type=row.get("detailType", ""),
            display_name=row.get("displayName") or None,
            balance=parse_money(row.get("quickBooksBalance", "")),
            bank_balance=(
                parse_money(row["bankBalance"])
                if row.get("bankBalance")
                else None
            ),
            balance_type=row.get("balanceType", ""),
            is_sub_account=bool(parent_name),
            is_active=True,
            is_default=True,
        )
        db.add(account)
        db.flush()
        key_to_id[(account.name, row["accountType"])] = account.id
        name_to_id[account.name] = account.id
        if parent_name:
            rows_with_parents.append(
                {
                    "id": account.id,
                    "parent_name": parent_name,
                    "account_type": row.get("parentType") or row["accountType"],
                }
            )

    # Second pass: set parent_id references. Sub-account parentage is what makes
    # the colon paths used by register/transaction categories (e.g.
    # "Automobile:Fuel") resolvable back to an account, so it must be wired.
    for item in rows_with_parents:
        parent_key = (item["parent_name"], item["account_type"])
        parent_id = key_to_id.get(parent_key)
        if not parent_id:
            # Fallback: try by name only
            parent_id = name_to_id.get(item["parent_name"])
        if parent_id:
            acct = db.query(Account).filter(Account.id == item["id"]).first()
            if acct:
                acct.parent_id = parent_id

    db.flush()
    print(f"    Seeded {len(name_to_id)} accounts")
    return name_to_id


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

def seed_customers(db: Session, company_id: int) -> dict[str, int]:
    """Seed customers. Returns display_name -> id mapping."""
    from app.models.customer import Customer

    existing_count = (
        db.query(Customer).filter(Customer.company_id == company_id).count()
    )
    if existing_count > 0:
        print(f"    Customers already seeded ({existing_count}), skipping")
        customers = (
            db.query(Customer).filter(Customer.company_id == company_id).all()
        )
        return {c.display_name: c.id for c in customers}

    data = load_json("customers.json")
    if not data:
        return {}

    name_to_id: dict[str, int] = {}

    # First pass: create all customers without parent references
    for row in data:
        name = row["name"]
        # Parse first/last name from display_name if no company
        first_name: str | None = None
        last_name: str | None = None
        if not row.get("companyName"):
            parts = name.split(" ", 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else None

        customer = Customer(
            company_id=company_id,
            display_name=name,
            first_name=first_name,
            last_name=last_name,
            company_name=row.get("companyName") or None,
            email=row.get("email") or None,
            phone=row.get("phone") or None,
            website=row.get("website") or None,
            mobile=row.get("mobile") or None,
            fax=row.get("fax") or None,
            billing_address=row.get("billingAddress") or None,
            shipping_address=row.get("shippingAddress") or None,
            balance=parse_money(row.get("openBalance", "0")),
            is_sub_customer=row.get("isSubCustomer", False),
            is_active=True,
        )
        db.add(customer)
        db.flush()
        name_to_id[name] = customer.id

    # Second pass: set parent references for sub-customers
    for row in data:
        if row.get("isSubCustomer") and row.get("parentCustomer"):
            parent_name = row["parentCustomer"]
            if parent_name in name_to_id:
                child = (
                    db.query(Customer)
                    .filter(Customer.id == name_to_id[row["name"]])
                    .first()
                )
                if child:
                    child.parent_id = name_to_id[parent_name]

    db.flush()
    print(f"    Seeded {len(name_to_id)} customers")
    return name_to_id


# ---------------------------------------------------------------------------
# Vendors
# ---------------------------------------------------------------------------

def seed_vendors(db: Session, company_id: int) -> dict[str, int]:
    """Seed vendors. Returns display_name -> id mapping."""
    from app.models.vendor import Vendor

    existing_count = (
        db.query(Vendor).filter(Vendor.company_id == company_id).count()
    )
    if existing_count > 0:
        print(f"    Vendors already seeded ({existing_count}), skipping")
        vendors = (
            db.query(Vendor).filter(Vendor.company_id == company_id).all()
        )
        return {v.display_name: v.id for v in vendors}

    data = load_json("vendors.json")
    if not data:
        return {}

    # Build account name -> id mapping for default categories
    from app.models.account import Account as AccountModel

    accounts = (
        db.query(AccountModel)
        .filter(AccountModel.company_id == company_id)
        .all()
    )
    account_name_map: dict[str, int] = {a.name: a.id for a in accounts}

    name_to_id: dict[str, int] = {}
    for row in data:
        vname = row["name"]
        default_cat_name = row.get("default_category")

        default_cat_id = None
        if default_cat_name and isinstance(default_cat_name, str):
            default_cat_id = account_name_map.get(default_cat_name)

        # Parse first/last name from JSON or display_name
        first_name = row.get("first_name")
        last_name = row.get("last_name")
        if not first_name and not row.get("companyName"):
            # For individual vendors, split display_name
            name_parts = vname.split(" ", 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else None

        vendor = Vendor(
            company_id=company_id,
            display_name=vname,
            first_name=first_name if isinstance(first_name, str) else None,
            last_name=last_name if isinstance(last_name, str) else None,
            company_name=row.get("companyName") or None,
            email=row.get("email") or None,
            phone=row.get("phone") or None,
            balance=parse_money(row.get("openBalance", "0")),
            is_active=True,
            street_address_1=row.get("street_address_1"),
            street_address_2=row.get("street_address_2"),
            city=row.get("city"),
            state=row.get("state"),
            zip_code=row.get("zip_code"),
            terms=row.get("terms"),
            default_expense_category_id=default_cat_id,
            routing_number=row.get("routing_number"),
            bank_account_number=row.get("bank_account_number"),
        )
        db.add(vendor)
        db.flush()
        name_to_id[vendor.display_name] = vendor.id

    print(f"    Seeded {len(name_to_id)} vendors")
    return name_to_id


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

def seed_items(
    db: Session, company_id: int, account_map: dict[str, int]
) -> dict[str, int]:
    """Seed products and services. Returns name -> id mapping."""
    from app.models.item import Item

    existing_count = (
        db.query(Item).filter(Item.company_id == company_id).count()
    )
    if existing_count > 0:
        print(f"    Items already seeded ({existing_count}), skipping")
        items = db.query(Item).filter(Item.company_id == company_id).all()
        return {i.name: i.id for i in items}

    data = load_json("items.json")
    if not data:
        return {}

    def resolve_account(acct_path: str) -> int | None:
        """Resolve an account name (possibly colon-separated path) to id."""
        if not acct_path:
            return None
        # Try exact match first
        if acct_path in account_map:
            return account_map[acct_path]
        # Try last segment of colon-separated path
        parts = acct_path.split(":")
        last = parts[-1].strip()
        if last in account_map:
            return account_map[last]
        return None

    name_to_id: dict[str, int] = {}
    for row in data:
        sales_price: float | None = None
        cost: float | None = None
        qty: float | None = None
        reorder: float | None = None

        if row.get("salesPrice"):
            try:
                sales_price = float(row["salesPrice"])
            except ValueError:
                sales_price = None
        if row.get("purchaseCost"):
            try:
                cost = float(row["purchaseCost"])
            except ValueError:
                cost = None
        if row.get("qtyOnHand"):
            try:
                qty = float(row["qtyOnHand"])
            except ValueError:
                qty = None
        if row.get("reorderPoint"):
            try:
                reorder = float(row["reorderPoint"])
            except ValueError:
                reorder = None

        item = Item(
            company_id=company_id,
            name=row["name"],
            sku=row.get("sku") or None,
            item_type=row.get("type", "Service"),
            description=row.get("description") or None,
            sales_price=sales_price,
            cost=cost,
            income_account_id=resolve_account(row.get("incomeAccount", "")),
            expense_account_id=resolve_account(row.get("expenseAccount", "")),
            asset_account_id=resolve_account(row.get("assetAccount", "")),
            qty_on_hand=qty,
            reorder_point=reorder,
            category=row.get("category") or None,
            is_active=True,
        )
        db.add(item)
        db.flush()
        name_to_id[item.name] = item.id

    print(f"    Seeded {len(name_to_id)} items")
    return name_to_id


# ---------------------------------------------------------------------------
# Tax Rates
# ---------------------------------------------------------------------------

def seed_tax_rates(db: Session) -> None:
    """Seed default tax rates."""
    from app.models.tax_rate import TaxRate

    existing_count = db.query(TaxRate).count()
    if existing_count > 0:
        print(f"    Tax rates already seeded ({existing_count}), skipping")
        return

    rates = [
        TaxRate(name="California (8%)", percent=8.0),
        TaxRate(name="Tucson (9.10%)", percent=9.1),
    ]
    for r in rates:
        db.add(r)
    db.flush()
    print(f"    Seeded {len(rates)} tax rates")


# ---------------------------------------------------------------------------
# Payment Terms
# ---------------------------------------------------------------------------

def seed_payment_terms(db: Session, company_id: int) -> None:
    """Seed payment terms from payment_terms.json."""
    from app.models.payment_term import PaymentTerm

    existing_count = (
        db.query(PaymentTerm).filter(PaymentTerm.company_id == company_id).count()
    )
    if existing_count > 0:
        print(f"    Payment terms already seeded ({existing_count}), skipping")
        return

    data = load_json("payment_terms.json")
    if not data:
        return

    terms = data.get("terms", []) if isinstance(data, dict) else data

    due_days_map: dict[str, int | None] = {
        "Due on receipt": 0,
        "Net 10": 10,
        "Net 15": 15,
        "Net 30": 30,
        "Net 60": 60,
    }

    count = 0
    for row in terms:
        name = row.get("name", "").strip()
        if not name:
            continue
        term = PaymentTerm(
            company_id=company_id,
            name=name,
            due_days=due_days_map.get(name),
        )
        db.add(term)
        count += 1

    db.flush()
    print(f"    Seeded {count} payment terms")


# ---------------------------------------------------------------------------
# Payment Methods
# ---------------------------------------------------------------------------

def seed_payment_methods(db: Session, company_id: int) -> None:
    """Seed default payment methods."""
    from app.models.payment_method import PaymentMethod

    existing_count = (
        db.query(PaymentMethod).filter(PaymentMethod.company_id == company_id).count()
    )
    if existing_count > 0:
        print(f"    Payment methods already seeded ({existing_count}), skipping")
        return

    methods = [
        {"name": "Cash", "is_credit_card": False},
        {"name": "Check", "is_credit_card": False},
        {"name": "Visa", "is_credit_card": True},
        {"name": "MasterCard", "is_credit_card": True},
        {"name": "Discover", "is_credit_card": True},
        {"name": "American Express", "is_credit_card": True},
        {"name": "Diners Club", "is_credit_card": True},
    ]

    count = 0
    for m in methods:
        method = PaymentMethod(
            company_id=company_id,
            name=m["name"],
            is_credit_card=m["is_credit_card"],
        )
        db.add(method)
        count += 1

    db.flush()
    print(f"    Seeded {count} payment methods")


# ---------------------------------------------------------------------------
# Terms
# ---------------------------------------------------------------------------

def seed_terms(db: Session) -> None:
    """Seed default payment terms from JSON."""
    from app.models.term import Term

    existing_count = db.query(Term).count()
    if existing_count > 0:
        print(f"    Terms already seeded ({existing_count}), skipping")
        return

    data = load_json("terms.json")
    if not data:
        return

    for t in data:
        db.add(Term(name=t["name"]))

    db.flush()
    print(f"    Seeded {len(data)} terms")


# ---------------------------------------------------------------------------
# Customer Types
# ---------------------------------------------------------------------------

def seed_customer_types(db: Session) -> None:
    """Seed customer types from JSON."""
    from app.models.customer_type import CustomerType

    existing_count = db.query(CustomerType).count()
    if existing_count > 0:
        print(f"    Customer types already seeded ({existing_count}), skipping")
        return

    data = load_json("customer_types.json")
    if not data:
        return

    for ct in data:
        db.add(CustomerType(name=ct["name"]))

    db.flush()
    print(f"    Seeded {len(data)} customer types")


# ---------------------------------------------------------------------------
# Bank Routing Numbers
# ---------------------------------------------------------------------------

def seed_bank_routing_numbers(db: Session) -> None:
    """Seed US bank routing (ABA) numbers from JSON."""
    from app.models.bank_routing_number import BankRoutingNumber

    existing = db.query(BankRoutingNumber).count()
    if existing > 0:
        print(f"    Bank routing numbers already seeded ({existing}), skipping")
        return

    data = load_json("bank_routing_numbers.json")
    if not data:
        return

    for entry in data:
        db.add(
            BankRoutingNumber(
                routing_number=entry["routing_number"],
                bank_name=entry["bank_name"],
                city=entry.get("city"),
                state=entry.get("state"),
            )
        )
    db.flush()
    print(f"    Seeded {len(data)} bank routing numbers")


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

def seed_categories(db: Session, company_id: int) -> None:
    """Seed product/service categories matching QuickBooks reference."""
    from app.models.category import Category

    existing = db.query(Category).filter(Category.company_id == company_id).count()
    if existing > 0:
        print(f"    Categories already seeded ({existing}), skipping")
        return

    # Top-level categories
    top_level = ["Design", "Landscaping", "Pest Control", "Automobile"]
    cat_ids: dict[str, int] = {}
    for name in top_level:
        cat = Category(company_id=company_id, name=name, parent_id=None)
        db.add(cat)
        db.flush()
        cat_ids[name] = cat.id

    # Sub-categories under Landscaping
    sub_landscaping = ["Fountains", "Sprinklers", "Decks and Patios", "Garden Lighting"]
    for name in sub_landscaping:
        db.add(Category(company_id=company_id, name=name, parent_id=cat_ids["Landscaping"]))

    # Sub-categories under Design
    sub_design = ["Design:Graphic Design", "Design:Interior Design"]
    for raw in sub_design:
        short = raw.split(":")[-1]
        db.add(Category(company_id=company_id, name=short, parent_id=cat_ids["Design"]))

    db.flush()
    print(f"    Seeded {len(top_level) + len(sub_landscaping) + len(sub_design)} categories")


# ---------------------------------------------------------------------------
# Employees
# ---------------------------------------------------------------------------

def seed_employees(db: Session, company_id: int) -> int:
    """Seed sample employees for Time Activity and payroll features."""
    from app.models.employee import Employee

    existing = db.query(Employee).filter(Employee.company_id == company_id).count()
    if existing > 0:
        print(f"    Employees already seeded ({existing}), skipping")
        return 0

    employees_data = [
        {"display_name": "Emily Platt", "first_name": "Emily", "last_name": "Platt", "email": "emily.platt@example.com", "hire_date": "2024-06-15", "status": "active"},
        {"display_name": "John Johnson", "first_name": "John", "last_name": "Johnson", "email": "john.johnson@example.com", "hire_date": "2023-01-10", "status": "active"},
        {"display_name": "Kari Steblay", "first_name": "Kari", "last_name": "Steblay", "email": "kari.steblay@example.com", "hire_date": "2024-03-20", "status": "active"},
        {"display_name": "Bill Lucchini", "first_name": "Bill", "last_name": "Lucchini", "email": "bill.lucchini@example.com", "hire_date": "2022-11-01", "status": "active"},
    ]
    for emp in employees_data:
        db.add(Employee(company_id=company_id, **emp))
    db.flush()
    return len(employees_data)
