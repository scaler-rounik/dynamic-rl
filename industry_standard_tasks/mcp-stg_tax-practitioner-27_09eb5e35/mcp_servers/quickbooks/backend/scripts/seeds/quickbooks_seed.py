"""Seed script for QuickBooks clone data.

Reads JSON files from seed_data/ and populates the database with:
- Company (Craig's Design and Landscaping Services)
- Chart of Accounts
- Customers
- Vendors
- Items / Products / Services
- Transactions (Invoices, Expenses, Bills, Sales)

Idempotent: skips seeding if the company already exists.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BACKEND_DIR = Path(__file__).resolve().parents[2]
SEED_DATA_DIR = BACKEND_DIR / "seed_data"

DEFAULT_COMPANY_ID = 1


# ---------------------------------------------------------------------------
# Helpers (used by sub-modules via import)
# ---------------------------------------------------------------------------

def parse_money(value: str) -> float:
    """Convert a money string like '$1,201.00' or '-$3,621.93' to float.

    Handles:
      - Dollar signs
      - Commas
      - Minus sign before or after dollar sign
      - Unicode minus (U+2212)
      - Empty strings -> 0.0
    """
    if not value or not value.strip():
        return 0.0
    cleaned = value.strip()
    # Replace unicode minus with ascii minus
    cleaned = cleaned.replace("\u2212", "-")
    # Remove $ and commas
    cleaned = cleaned.replace("$", "").replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_date(date_str: str) -> str:
    """Normalise various date formats to YYYY-MM-DD."""
    if not date_str or not date_str.strip():
        return ""

    date_str = date_str.strip()

    # Try MM/DD/YYYY
    for fmt in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Already YYYY-MM-DD?
    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        return date_str

    return date_str


def load_json(filename: str) -> list | dict:
    """Load a JSON file from the seed_data directory."""
    path = SEED_DATA_DIR / filename
    if not path.exists():
        print(f"    WARNING: {path} not found, skipping")
        return []
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Seeders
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
    # Track rows with parents for second pass
    rows_with_parents: list[dict] = []
    sub_account_rows: list[dict] = []

    for row in data:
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
            is_sub_account=bool(row.get("parentAccount")),
            is_active=True,
        )
        db.add(account)
        db.flush()
        key_to_id[(account.name, row["accountType"])] = account.id
        name_to_id[account.name] = account.id
        if row.get("parentAccount"):
            rows_with_parents.append(
                {"id": account.id, "parent_name": row["parentAccount"],
                 "account_type": row["accountType"]}
            )

    # Second pass: set parent_id references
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

        if row.get("isSubAccount") and row.get("parentName"):
            sub_account_rows.append(row)

    # Second pass: wire up parent_id for sub-accounts
    for row in sub_account_rows:
        parent_name = row["parentName"]
        if parent_name in name_to_id:
            child = (
                db.query(Account)
                .filter(Account.id == name_to_id[row["name"]])
                .first()
            )
            if child:
                child.parent_id = name_to_id[parent_name]

    db.flush()
    print(f"    Seeded {len(name_to_id)} accounts")
    return name_to_id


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


def seed_invoices(
    db: Session,
    company_id: int,
    customer_map: dict[str, int],
) -> int:
    """Seed invoice transactions from invoices.json."""
    from app.models.transaction import Transaction

    data = load_json("invoices.json")
    if not data:
        return 0

    count = 0
    for row in data:
        customer_name = row.get("customer", "")
        customer_id = _resolve_customer(customer_name, customer_map)

        txn = Transaction(
            company_id=company_id,
            txn_type="Invoice",
            txn_number=row.get("number") or None,
            txn_date=parse_date(row.get("date", "")),
            customer_id=customer_id,
            total=parse_money(row.get("amount", "0")),
            balance_due=_parse_balance_due(row),
            status=row.get("status", ""),
            payee_name=customer_name,
        )
        db.add(txn)
        count += 1

    db.flush()
    return count


def _resolve_customer(
    name: str, customer_map: dict[str, int]
) -> int | None:
    """Resolve a customer name (possibly with sub-customer via colon) to id."""
    if not name:
        return None
    # Try exact match
    if name in customer_map:
        return customer_map[name]
    # Sub-customer format "Parent:Child"
    if ":" in name:
        child = name.split(":")[-1].strip()
        if child in customer_map:
            return customer_map[child]
    return None


def _parse_balance_due(row: dict) -> float:
    """Extract balance_due from a row, handling partial-payment status text."""
    status = row.get("status", "")
    total = parse_money(row.get("amount", "0"))

    if status in ("Paid", "Closed", "Deposited", "Applied"):
        return 0.0

    # Check for "Partially paid, $X.XX due"
    match = re.search(r"\$[\d,]+\.?\d*\s+due", status)
    if match:
        due_str = match.group(0).replace("due", "").strip()
        return parse_money(due_str)

    return total


def seed_expenses(
    db: Session,
    company_id: int,
    vendor_map: dict[str, int],
) -> int:
    """Seed expense transactions from expenses.json."""
    from app.models.transaction import Transaction, TransactionLine

    data = load_json("expenses.json")
    if not data:
        return 0

    count = 0
    txns_with_category: list[tuple[Transaction, str]] = []
    for row in data:
        # Skip Bill-type entries; they are seeded separately via seed_bills()
        if row.get("type") == "Bill":
            continue

        vendor_name = row.get("payee", "")
        vendor_id = vendor_map.get(vendor_name)
        txn_type = row.get("type", "Expense")

        is_purchase_order = txn_type == "Purchase Order"
        total = parse_money(row.get("total", "0"))

        # All expense-side transactions are stored as positive amounts
        if total < 0:
            total = abs(total)

        status = "Paid"
        balance_due = 0.0
        if is_purchase_order:
            status = "Open"
            balance_due = total

        due_date_raw = row.get("due_date", "")
        due_date = parse_date(due_date_raw) if due_date_raw else None

        category = row.get("category") or None

        txn = Transaction(
            company_id=company_id,
            txn_type=txn_type,
            txn_number=row.get("number") or None,
            txn_date=parse_date(row.get("date", "")),
            due_date=due_date,
            vendor_id=vendor_id,
            total=total,
            balance_due=balance_due,
            status=status,
            category=category,
            payee_name=vendor_name or None,
            memo=row.get("memo") or None,
            class_name=row.get("class_name") or None,
            location=row.get("location") or None,
        )
        db.add(txn)
        if category and category != "--Split--":
            txns_with_category.append((txn, category))
        count += 1

    db.flush()

    # Create line items so View/Edit can pre-fill category details
    for txn, cat in txns_with_category:
        line = TransactionLine(
            transaction_id=txn.id,
            line_number=1,
            category=cat,
            description=txn.memo or "",
            amount=txn.total or 0.0,
        )
        db.add(line)

    # Also create a fallback line for --Split-- POs so edit form shows the amount
    for txn in db.query(Transaction).filter(
        Transaction.company_id == company_id,
        Transaction.txn_type == "Purchase Order",
        Transaction.category == "--Split--",
    ).all():
        existing = db.query(TransactionLine).filter(TransactionLine.transaction_id == txn.id).first()
        if not existing:
            db.add(TransactionLine(
                transaction_id=txn.id,
                line_number=1,
                description=txn.memo or "",
                amount=txn.total or 0.0,
            ))
    db.flush()

    return count


def seed_bills(
    db: Session,
    company_id: int,
    vendor_map: dict[str, int],
    customer_map: dict[str, int] | None = None,
) -> int:
    """Seed bill transactions from bills.json."""
    from datetime import datetime as _dt, timedelta as _td

    from app.models.transaction import Transaction, TransactionLine

    data = load_json("bills.json")
    if not data:
        return 0

    # Map vendor names to reasonable expense categories for line items
    VENDOR_CATEGORY_MAP: dict[str, str] = {
        "PG&E": "Utilities",
        "Cal Telephone": "Utilities:Telephone",
        "Norton Lumber and Building Materials": "Job Expenses:Job Materials",
        "Robertson & Associates": "Legal & Professional Fees",
        "Brosnahan Insurance Agency": "Insurance",
        "Diego's Road Warrior Bodyshop": "Automobile",
        "Books by Bessie": "Office Supplies",
        "Tim Philip Masonry": "Job Expenses:Cost of Labor",
        "Hall Properties": "Rent or Lease",
        "Hicks Hardware": "Job Expenses:Job Materials",
        "Computers by Jenni": "Equipment Rental",
    }

    count = 0
    all_txns: list[tuple[Transaction, str]] = []
    for row in data:
        vendor_name = row.get("payee", "")
        vendor_id = vendor_map.get(vendor_name)

        txn_date_str = parse_date(row.get("date", ""))

        # Compute due_date as txn_date + 30 days (standard net-30 terms)
        due_date_str: str | None = None
        if txn_date_str:
            try:
                _d = _dt.strptime(txn_date_str, "%Y-%m-%d").date()
                due_date_str = (_d + _td(days=30)).strftime("%Y-%m-%d")
            except ValueError:
                pass

        total = parse_money(row.get("total", "0"))
        is_paid = row.get("paid", False)
        category = row.get("category") or VENDOR_CATEGORY_MAP.get(vendor_name) or None

        txn = Transaction(
            company_id=company_id,
            txn_type="Bill",
            txn_number=row.get("number") or None,
            txn_date=txn_date_str,
            due_date=due_date_str,
            vendor_id=vendor_id,
            total=total,
            balance_due=0.0 if is_paid else total,
            status="Paid" if is_paid else "Open",
            category=category,
            payee_name=vendor_name or None,
        )
        db.add(txn)
        if category and category != "--Split--":
            all_txns.append((txn, category))
        count += 1

    db.flush()

    # Descriptions for each category to make bill details more realistic
    CATEGORY_DESCRIPTIONS: dict[str, str] = {
        "Utilities": "Monthly utility service",
        "Utilities:Telephone": "Monthly telephone service",
        "Job Expenses:Job Materials": "Construction materials",
        "Legal & Professional Fees": "Professional consulting services",
        "Insurance": "Business insurance premium",
        "Automobile": "Vehicle maintenance and repair",
        "Office Supplies": "Office supplies and materials",
        "Job Expenses:Cost of Labor": "Masonry labor services",
        "Rent or Lease": "Monthly office rent",
        "Equipment Rental": "Computer equipment rental",
    }

    # Some vendors have billable items to customers
    BILLABLE_VENDORS: dict[str, str] = {
        "Norton Lumber and Building Materials": "Cool Cars",
        "Tim Philip Masonry": "Cool Cars",
        "Hicks Hardware": "Jeff's Jalopies",
    }

    # Create line items so View/Edit can pre-fill category details
    cust_map = customer_map or {}
    for txn, cat in all_txns:
        vendor = txn.payee_name or ""
        is_billable = vendor in BILLABLE_VENDORS
        customer_name = BILLABLE_VENDORS.get(vendor)
        customer_id = cust_map.get(customer_name) if customer_name else None
        line = TransactionLine(
            transaction_id=txn.id,
            line_number=1,
            category=cat,
            description=CATEGORY_DESCRIPTIONS.get(cat, ""),
            amount=txn.total or 0.0,
            billable=is_billable,
            customer_name=customer_name,
            customer_id=customer_id,
        )
        db.add(line)
    db.flush()

    return count


PAYMENT_TXN_TYPES = {
    "Expense", "Cash Expense", "Cash Purchase", "Credit Card Expense",
    "Credit Card Credit", "Check", "Bill", "Bill Payment",
    "Bill Payment (Check)", "Bill Payment (Credit Card)", "Purchase Order",
    "Vendor Credit", "Credit Card Payment", "Transfer", "CC-Credit",
}

DEPOSIT_TXN_TYPES = {
    "Invoice", "Sales Receipt", "Payment", "Deposit",
    "Credit Memo", "Refund", "Refund Receipt",
}


def seed_register_transactions(
    db: Session,
    company_id: int,
    account_map: dict[str, int],
    vendor_map: dict[str, int] | None = None,
    customer_map: dict[str, int] | None = None,
) -> int:
    """Seed register (bank ledger) transactions from register_transactions.json.

    For each register entry, also creates a corresponding Transaction record
    so the Edit button can navigate via txnId.
    """
    from app.models.register_transaction import RegisterTransaction
    from app.models.transaction import Transaction

    vendor_map = vendor_map or {}
    customer_map = customer_map or {}

    existing_count = (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .count()
    )
    if existing_count > 0:
        print(f"    Register transactions already seeded ({existing_count}), skipping")
        return existing_count

    data = load_json("register_transactions.json")
    if not data:
        return 0

    # Pre-build set of invoice numbers already claimed by canonical Invoice
    # transactions (from seed_sales_transactions). Register entries that
    # reference the same refNo are journal/ledger lines, not new invoices —
    # store them as 'Journal' type so they don't pollute the invoice listing.
    from app.models.transaction import Transaction as _Txn
    existing_invoice_numbers: set[str] = {
        row[0]
        for row in db.query(_Txn.txn_number)
        .filter(
            _Txn.company_id == company_id,
            _Txn.txn_type == "Invoice",
            _Txn.txn_number.isnot(None),
        )
        .all()
    }

    count = 0
    for row in data:
        target_account_name = row.get("targetAccount", "")
        account_id = account_map.get(target_account_name)
        if not account_id:
            print(f"    WARNING: account '{target_account_name}' not found, skipping")
            continue

        txn_type = row.get("type", "")
        txn_date = parse_date(row.get("date", ""))
        payee = row.get("payee") or None
        memo = row.get("memo") or None
        ref_no = row.get("refNo") or None
        payment = row.get("payment")
        deposit = row.get("deposit")
        category = row.get("account") or None

        total = abs(payment) if payment else (abs(deposit) if deposit else 0.0)

        # Resolve vendor/customer from payee name
        vendor_id = None
        customer_id = None
        if payee:
            if txn_type in PAYMENT_TXN_TYPES:
                vendor_id = vendor_map.get(payee)
            elif txn_type in DEPOSIT_TXN_TYPES:
                customer_id = customer_map.get(payee)

        # Register entries whose type='Invoice' and refNo matches an existing
        # canonical invoice are journal/ledger lines — store as 'Journal' so
        # they don't appear in the invoice listing.
        # Similarly, expense-type register entries are stored as 'Journal' so
        # they don't appear on the expenses page (canonical expense transactions
        # are seeded separately via seed_expenses / seed_bills).
        stored_txn_type = txn_type
        if txn_type == "Invoice" and ref_no and ref_no in existing_invoice_numbers:
            stored_txn_type = "Journal"
        elif txn_type in PAYMENT_TXN_TYPES:
            stored_txn_type = "Journal"

        # Create a Transaction so the register Edit button can use txnId
        txn = Transaction(
            company_id=company_id,
            txn_type=stored_txn_type,
            txn_number=ref_no,
            txn_date=txn_date,
            account_id=account_id,
            vendor_id=vendor_id,
            customer_id=customer_id,
            payee_name=payee,
            total=total,
            subtotal=total,
            tax_amount=0.0,
            balance_due=0.0,
            status="Paid",
            memo=memo,
            category=category,
        )
        db.add(txn)
        db.flush()
        txn_id = txn.id

        reg_txn = RegisterTransaction(
            company_id=company_id,
            account_id=account_id,
            transaction_id=txn_id,
            txn_date=txn_date,
            ref_no=ref_no,
            txn_type=txn_type,
            payee=payee,
            account_name=category,
            memo=memo,
            payment=payment,
            deposit=deposit,
            is_reconciled=False,
        )
        db.add(reg_txn)
        count += 1

    db.flush()
    return count


def seed_inventory_opening_balance(db: Session, company_id: int) -> int:
    """Post an opening-balance entry so each inventory asset account ties to stock on hand.

    Items are seeded with ``qty_on_hand`` directly, but nothing posts the corresponding
    starting value to the asset account. The register therefore holds only the movements
    that came *after* opening (purchases and COGS), leaving a balance that can even go
    negative and never matches Products & Services.

    The opening amount is derived from the items themselves:

        opening = SUM(qty_on_hand * cost) - (existing deposits - existing payments)

    so that ``opening + purchases - COGS`` equals the inventory valuation by
    construction, and the two views cannot drift apart.

    Must run AFTER items and all inventory movements are seeded. Returns the number of
    accounts adjusted.
    """
    from app.models.account import Account
    from app.models.item import Item
    from app.models.register_transaction import RegisterTransaction
    from app.models.transaction import Transaction

    OPENING_MEMO = "Opening inventory value"

    inventory_items = (
        db.query(Item)
        .filter(
            Item.company_id == company_id,
            Item.item_type == "Inventory",
            Item.asset_account_id.isnot(None),
        )
        .all()
    )
    if not inventory_items:
        return 0

    # Target valuation per asset account
    targets: dict[int, float] = {}
    for item in inventory_items:
        value = float(item.qty_on_hand or 0) * float(item.cost or 0)
        targets[item.asset_account_id] = targets.get(item.asset_account_id, 0.0) + value

    adjusted = 0

    for account_id, target in targets.items():
        account = (
            db.query(Account)
            .filter(Account.id == account_id, Account.company_id == company_id)
            .first()
        )
        if account is None:
            continue

        existing = (
            db.query(RegisterTransaction)
            .filter(
                RegisterTransaction.company_id == company_id,
                RegisterTransaction.account_id == account_id,
            )
            .all()
        )

        # Idempotent — never stack opening entries on repeated runs.
        if any((r.memo or "") == OPENING_MEMO for r in existing):
            continue

        net_movement = sum(
            float(r.deposit or 0) - float(r.payment or 0) for r in existing
        )
        opening = round(target - net_movement, 2)
        if abs(opening) < 0.01:
            continue

        # Date it before every movement so the running balance builds from opening.
        movement_dates = [r.txn_date for r in existing if r.txn_date]
        if movement_dates:
            earliest = min(movement_dates)
            try:
                opening_date = (
                    datetime.strptime(earliest, "%Y-%m-%d") - timedelta(days=1)
                ).strftime("%Y-%m-%d")
            except ValueError:
                opening_date = earliest
        else:
            opening_date = datetime.now().strftime("%Y-%m-%d")

        txn = Transaction(
            company_id=company_id,
            txn_type="Journal",
            txn_number=None,
            txn_date=opening_date,
            account_id=account_id,
            payee_name=None,
            total=abs(opening),
            subtotal=abs(opening),
            tax_amount=0.0,
            balance_due=0.0,
            status="Paid",
            memo=OPENING_MEMO,
            category=account.name,
        )
        db.add(txn)
        db.flush()

        db.add(
            RegisterTransaction(
                company_id=company_id,
                account_id=account_id,
                transaction_id=txn.id,
                txn_date=opening_date,
                ref_no=None,
                txn_type="Inventory Starting Value",
                payee=None,
                account_name=account.name,
                memo=OPENING_MEMO,
                payment=abs(opening) if opening < 0 else None,
                deposit=opening if opening > 0 else None,
                is_reconciled=False,
            )
        )
        adjusted += 1

    db.flush()
    return adjusted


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
# Per-invoice line-item definitions
# (item_name, description, quantity, unit_price)
# Every set is hand-verified to sum to the invoice total.
# ---------------------------------------------------------------------------
_INVOICE_LINE_DATA: dict[str, list[tuple[str, str, float, float]]] = {
    # Amy's Bird Sanctuary – $108.00
    "1001": [
        ("Trimming",      "Tree and Shrub Trimming",  1.0, 35.00),
        ("Pest Control",  "Pest Control Services",    1.0, 35.00),
        ("Rocks",         "Garden Rocks",             1.0, 22.50),
        ("Soil",          "2 cubic ft. bag",          1.0, 15.50),
    ],
    # Cool Cars – $2,369.52
    "1004": [
        ("Rock Fountain", "Rock Fountain",                   8.0, 275.00),
        ("Design",        "Custom Design",                   1.0,  75.00),
        ("Rocks",         "Garden Rocks",                    4.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,   4.52),
    ],
    # Freeman Sporting Goods:55 Twin Lane – $54.00
    "1005": [
        ("Installation",  "Installation of landscape design", 1.0, 50.00),
        ("Soil",          "2 cubic ft. bag",                  1.0,  4.00),
    ],
    # Freeman Sporting Goods:55 Twin Lane – $86.40
    "1006": [
        ("Design",        "Custom Design",           1.0, 75.00),
        ("Trimming",      "Tree and Shrub Trimming", 1.0, 11.40),
    ],
    # John Melton – $750.00
    "1007": [
        ("Rock Fountain", "Rock Fountain",                   2.0, 275.00),
        ("Installation",  "Installation of landscape design", 4.0,  50.00),
    ],
    # Travis Waldron – $103.55
    "1009": [
        ("Rocks",    "Garden Rocks",         2.0, 22.50),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Sod",      "Sod",                  1.0, 15.00),
        ("Soil",     "2 cubic ft. bag",      1.0,  8.55),
    ],
    # Weiskopf Consulting – $375.00
    "1010": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 2.0,  50.00),
    ],
    # Shara Barnett:Barnett Design – $274.50
    "1012": [
        ("Design",  "Custom Design",  3.0, 75.00),
        ("Rocks",   "Garden Rocks",   2.0, 22.50),
        ("Pump",    "Fountain Pump",  1.0,  4.50),
    ],
    # Travis Waldron – $81.00
    "1013": [
        ("Design",           "Custom Design",  1.0, 75.00),
        ("Sprinkler Pipes",  "Sprinkler Pipes", 1.0,  4.00),
        ("Sprinkler Heads",  "Sprinkler Heads", 1.0,  2.00),
    ],
    # Paulsen Medical Supplies – $954.75
    "1015": [
        ("Rock Fountain", "Rock Fountain",    3.0, 275.00),
        ("Design",        "Custom Design",    1.0,  75.00),
        ("Rocks",         "Garden Rocks",     2.0,  22.50),
        ("Soil",          "2 cubic ft. bag",  1.0,   9.75),
    ],
    # Kookies by Kathy – $75.00
    "1016": [
        ("Design", "Custom Design", 1.0, 75.00),
    ],
    # Sushi by Katsuyuki – $80.00
    "1017": [
        ("Pest Control", "Pest Control Services", 1.0, 35.00),
        ("Sod",          "Sod",                   3.0, 15.00),
    ],
    # Sushi by Katsuyuki – $80.00
    "1018": [
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Sod",      "Sod",                     3.0, 15.00),
    ],
    # Sushi by Katsuyuki – $80.00
    "1019": [
        ("Sod",      "Sod",                   2.0, 15.00),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Pump",     "Fountain Pump",           1.0, 15.00),
    ],
    # Amy's Bird Sanctuary – $459.00
    "1021": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 3.0,  50.00),
        ("Rocks",         "Garden Rocks",                    1.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,  11.50),
    ],
    # Jeff's Jalopies – $81.00
    "1022": [
        ("Design",           "Custom Design",   1.0, 75.00),
        ("Sprinkler Pipes",  "Sprinkler Pipes",  1.0,  4.00),
        ("Sprinkler Heads",  "Sprinkler Heads",  1.0,  2.00),
    ],
    # Red Rock Diner – $70.00
    "1023": [
        ("Trimming", "Tree and Shrub Trimming", 2.0, 35.00),
    ],
    # Amy's Bird Sanctuary – $205.00
    "1025": [
        ("Design",   "Custom Design",           2.0, 75.00),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Soil",     "2 cubic ft. bag",         2.0, 10.00),
    ],
    # Bill's Windsurf Shop – $85.00
    "1027": [
        ("Pest Control", "Pest Control Services",           1.0, 35.00),
        ("Installation", "Installation of landscape design", 1.0, 50.00),
    ],
    # Freeman Sporting Goods:55 Twin Lane – $81.00
    "1028": [
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Sod",      "Sod",                     1.0, 15.00),
        ("Rocks",    "Garden Rocks",            1.0, 22.50),
        ("Soil",     "2 cubic ft. bag",         1.0,  8.50),
    ],
    # Dukes Basketball Camp – $460.40
    "1029": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 3.0,  50.00),
        ("Rocks",         "Garden Rocks",                    1.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,  12.90),
    ],
    # Travis Waldron – $414.72
    "1032": [
        ("Rock Fountain", "Rock Fountain",           1.0, 275.00),
        ("Rocks",         "Garden Rocks",            2.0,  22.50),
        ("Trimming",      "Tree and Shrub Trimming", 2.0,  35.00),
        ("Soil",          "2 cubic ft. bag",         2.0,  10.00),
        ("Pump",          "Fountain Pump",            1.0,   4.72),
    ],
    # Geeta Kalapatapu – $629.10
    "1033": [
        ("Rock Fountain", "Rock Fountain",  2.0, 275.00),
        ("Rocks",         "Garden Rocks",   3.0,  22.50),
        ("Soil",          "2 cubic ft. bag", 1.0,  11.60),
    ],
    # Rondonuwu Fruit and Vegi – $78.60
    "1034": [
        ("Trimming",     "Tree and Shrub Trimming", 1.0, 35.00),
        ("Pest Control", "Pest Control Services",   1.0, 35.00),
        ("Soil",         "2 cubic ft. bag",         1.0,  8.60),
    ],
    # Mark Cho – $314.28
    "1035": [
        ("Rock Fountain", "Rock Fountain",  1.0, 275.00),
        ("Rocks",         "Garden Rocks",   1.0,  22.50),
        ("Soil",          "2 cubic ft. bag", 1.0,  16.78),
    ],
    # Freeman Sporting Goods:0969 Ocean View Road – $477.50
    "1036": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 3.0,  50.00),
        ("Rocks",         "Garden Rocks",                    2.0,  22.50),
        ("Pump",          "Fountain Pump",                   1.0,   7.50),
    ],
    # Sonnenschein Family Store – $362.07
    "1037": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 1.0,  50.00),
        ("Rocks",         "Garden Rocks",                    1.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,  14.57),
    ],
}


def _invoice_line_items(
    invoice_number: str | None,
    total: float,
    item_map: dict[str, int],
) -> list[dict]:
    """Return InvoiceLine dicts for the given invoice, summing exactly to total.

    Uses the hardcoded per-invoice map when available; falls back to a simple
    2-line split (Rock Fountain + remainder, or Design + remainder) otherwise.
    """
    if total <= 0:
        return []

    raw = _INVOICE_LINE_DATA.get(invoice_number or "")
    if raw:
        return [
            {
                "item_id": item_map.get(name),
                "item_name": name,
                "description": desc,
                "quantity": qty,
                "unit_price": price,
                "amount": round(qty * price, 2),
            }
            for name, desc, qty, price in raw
        ]

    # Fallback: generic split for any invoice not in the map
    if total >= 275.0:
        remainder = round(total - 275.0, 2)
        lines: list[dict] = [{
            "item_id": item_map.get("Rock Fountain"),
            "item_name": "Rock Fountain",
            "description": "Rock Fountain",
            "quantity": 1.0,
            "unit_price": 275.0,
            "amount": 275.0,
        }]
        if remainder > 0.005:
            lines.append({
                "item_id": item_map.get("Installation"),
                "item_name": "Installation",
                "description": "Installation of landscape design",
                "quantity": 1.0,
                "unit_price": remainder,
                "amount": remainder,
            })
        return lines

    qty_d = max(1, int(total / 75.0))
    first = round(min(qty_d * 75.0, total), 2)
    rem = round(max(total - first, 0.0), 2)
    lines = [{
        "item_id": item_map.get("Design"),
        "item_name": "Design",
        "description": "Custom Design",
        "quantity": float(qty_d),
        "unit_price": 75.0,
        "amount": first,
    }]
    if rem > 0.005:
        lines.append({
            "item_id": item_map.get("Trimming"),
            "item_name": "Trimming",
            "description": "Tree and Shrub Trimming",
            "quantity": 1.0,
            "unit_price": rem,
            "amount": rem,
        })
    return lines


def seed_invoice_records(
    db: Session,
    company_id: int,
    item_map: dict[str, int],
) -> int:
    """Create Invoice + InvoiceLine records for every Invoice-type Transaction.

    Must be called AFTER seed_register_transactions so all Transaction rows
    (including those created by the register seeder) are present.
    Idempotent: skips any transaction that already has an Invoice record so it
    is safe to call multiple times without creating duplicates.
    Each Invoice is linked back to its Transaction via transaction_id so the
    edit/view form can load the full detail (customer, dates, line items).
    Line items are crafted to sum exactly to the invoice total.
    Dates are stored as YYYY-MM-DD (ISO); the frontend converts to MM/DD/YYYY.
    """
    from app.models.customer import Customer
    from app.models.invoice import Invoice, InvoiceLine
    from app.models.transaction import Transaction
    from datetime import datetime as _dt, timedelta as _td

    # Build sets for idempotency:
    # - covered_txn_ids  : transaction IDs already linked to an Invoice
    # - covered_numbers  : invoice numbers already claimed by an Invoice
    # Register-seeded Invoice-type transactions often reuse invoice numbers
    # from sales_transactions (they are ledger entries, not standalone
    # invoices). Skipping by number avoids UNIQUE constraint violations.
    covered_txn_ids: set[int] = set()
    covered_numbers: set[str] = set()
    for row in (
        db.query(Invoice.transaction_id, Invoice.invoice_number)
        .filter(Invoice.company_id == company_id)
        .all()
    ):
        if row[0] is not None:
            covered_txn_ids.add(row[0])
        if row[1] is not None:
            covered_numbers.add(row[1])

    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type == "Invoice",
        )
        .order_by(Transaction.id)
        .all()
    )

    count = 0
    for txn in txns:
        if txn.id in covered_txn_ids:
            continue  # already has an Invoice record
        txn_num = txn.txn_number or ""
        if txn_num and txn_num in covered_numbers:
            continue  # duplicate number — register ledger entry for an existing invoice, skip
        use_invoice_number: str | None = txn_num or None

        invoice_date = txn.txn_date or ""
        due_date = txn.due_date or ""

        # Compute due_date (Net 30) when missing
        if invoice_date and not due_date:
            try:
                d = _dt.strptime(invoice_date, "%Y-%m-%d").date()
                due_date = (d + _td(days=30)).strftime("%Y-%m-%d")
            except ValueError:
                pass

        # Normalise status to a clean Invoice status value
        raw = (txn.status or "").lower()
        if "deposited" in raw:
            status = "Deposited"
        elif "paid" in raw and "partially" not in raw:
            status = "Paid"
        elif "overdue" in raw:
            status = "Overdue"
        else:
            status = "Open"

        # Resolve customer display name — preserve full "Parent:Child" format
        customer_name = txn.payee_name or ""
        if not customer_name and txn.customer_id:
            cust = db.query(Customer).filter(Customer.id == txn.customer_id).first()
            if cust:
                customer_name = cust.display_name or ""

        total = txn.total or 0.0
        balance_due = txn.balance_due if txn.balance_due is not None else total

        inv = Invoice(
            company_id=company_id,
            transaction_id=txn.id,
            customer_id=txn.customer_id,
            customer_name=customer_name,
            invoice_number=txn.txn_number or None,
            invoice_date=invoice_date,
            due_date=due_date,
            status=status,
            subtotal=total,
            total=total,
            balance_due=balance_due,
        )
        db.add(inv)
        db.flush()

        # Track this number so later duplicates in the same run are skipped
        if txn_num:
            covered_numbers.add(txn_num)

        for j, li in enumerate(_invoice_line_items(txn.txn_number, total, item_map)):
            db.add(InvoiceLine(
                invoice_id=inv.id,
                line_number=j + 1,
                line_type="item",
                item_id=li["item_id"],
                item_name=li["item_name"],
                description=li["description"],
                quantity=li["quantity"],
                unit_price=li["unit_price"],
                amount=li["amount"],
            ))

        count += 1

    db.flush()
    return count


# ---------------------------------------------------------------------------
# Per-estimate hardcoded line items: (item_name, description, qty, unit_price)
# Amounts must sum exactly to the estimate total from sales_transactions.json.
# ---------------------------------------------------------------------------
_ESTIMATE_LINE_DATA: dict[str, list[tuple[str, str, float, float]]] = {
    # Sonnenschein Family Store — $362.07
    "1001": [
        ("Trimming", "Tree and Shrub Trimming", 2.0, 35.00),
        ("Pest Control", "Pest Control Services", 2.0, 35.00),
        ("Rocks", "Garden Rocks", 5.0, 22.50),
        ("Soil", "2 cubic ft. bag", 4.0, 15.50),
        ("Design", "Custom Design", 1.0, 47.57),
    ],
    # Paulsen Medical Supplies — $1,005.00
    "1002": [
        ("Rock Fountain", "Rock Fountain", 3.0, 275.00),
        ("Installation", "Installation of landscape design", 1.0, 180.00),
    ],
    # Red Rock Diner — $70.00
    "1003": [
        ("Design", "Custom Design", 1.0, 70.00),
    ],
    # Geeta Kalapatapu — $582.50
    "1004": [
        ("Rock Fountain", "Rock Fountain", 1.0, 275.00),
        ("Installation", "Installation of landscape design", 1.0, 200.00),
        ("Rocks", "Garden Rocks", 4.0, 22.50),
        ("Soil", "2 cubic ft. bag", 1.0, 17.50),
    ],
}


def seed_estimate_records(
    db: Session,
    company_id: int,
    customer_map: dict[str, int],
    item_map: dict[str, int],
) -> int:
    """Create Estimate + EstimateLine + linked Transaction records.

    Reads Estimate-type entries from sales_transactions.json and seeds them
    properly so both the estimates listing (queries estimates table) and the
    estimate form (queries by transaction_id) work correctly.
    Idempotent: skips if any Estimate records already exist for this company.
    """
    from app.models.estimate import Estimate, EstimateLine
    from app.models.transaction import Transaction, TransactionLine
    from datetime import datetime as _dt, timedelta as _td

    existing = (
        db.query(Estimate).filter(Estimate.company_id == company_id).count()
    )
    if existing > 0:
        print(f"    Estimate records already seeded ({existing}), skipping")
        return existing

    data = load_json("sales_transactions.json")
    estimates_data = [r for r in data if r.get("type") == "Estimate"]
    if not estimates_data:
        return 0

    count = 0
    for idx, row in enumerate(estimates_data):
        customer_name = row.get("customer", "")
        customer_id = _resolve_customer(customer_name, customer_map)
        total = parse_money(row.get("amount", "0"))
        status_raw = row.get("status", "Pending")
        estimate_date = parse_date(row.get("date", ""))

        # Normalise status
        sl = status_raw.lower()
        if "closed" in sl:
            status = "Closed"
        elif "accepted" in sl:
            status = "Accepted"
        elif "declined" in sl or "rejected" in sl:
            status = "Declined"
        elif "expired" in sl:
            status = "Expired"
        else:
            status = "Pending"

        # Expiration = estimate_date + 30 days
        expiration_date = ""
        if estimate_date:
            try:
                d = _dt.strptime(estimate_date, "%Y-%m-%d").date()
                expiration_date = (d + _td(days=30)).strftime("%Y-%m-%d")
            except ValueError:
                pass

        # Assign sequential estimate numbers (1001, 1002, ...)
        estimate_number = str(1001 + idx)

        # Build line items from hardcoded map keyed by sequential number
        raw_lines = _ESTIMATE_LINE_DATA.get(estimate_number, [])
        if not raw_lines:
            # Fallback via invoice helper (handles totals correctly)
            raw_lines_dicts = _invoice_line_items(None, total, item_map)
        else:
            raw_lines_dicts = [
                {
                    "item_id": item_map.get(name),
                    "item_name": name,
                    "description": desc,
                    "quantity": qty,
                    "unit_price": price,
                    "amount": round(qty * price, 2),
                }
                for name, desc, qty, price in raw_lines
            ]

        # Create Transaction record (mirrors _sync_transaction in API)
        txn = Transaction(
            company_id=company_id,
            txn_type="Estimate",
            txn_number=estimate_number,
            txn_date=estimate_date,
            due_date=expiration_date,
            customer_id=customer_id,
            payee_name=customer_name or None,
            subtotal=total,
            tax_amount=0.0,
            total=total,
            balance_due=total,
            status=status,
        )
        db.add(txn)
        db.flush()

        # Create TransactionLine records
        for j, li in enumerate(raw_lines_dicts):
            db.add(TransactionLine(
                transaction_id=txn.id,
                line_number=j + 1,
                item_id=li.get("item_id"),
                description=li.get("description"),
                quantity=li.get("quantity", 1.0),
                unit_price=li.get("unit_price", 0.0),
                amount=li.get("amount", 0.0),
            ))

        # Create Estimate record linked to the Transaction
        est = Estimate(
            company_id=company_id,
            transaction_id=txn.id,
            customer_id=customer_id,
            customer_name=customer_name or None,
            estimate_number=estimate_number,
            estimate_date=estimate_date,
            expiration_date=expiration_date,
            status=status,
            subtotal=total,
            total=total,
        )
        db.add(est)
        db.flush()

        # Create EstimateLine records
        for j, li in enumerate(raw_lines_dicts):
            db.add(EstimateLine(
                estimate_id=est.id,
                line_number=j + 1,
                line_type="item",
                item_id=li.get("item_id"),
                item_name=li.get("item_name"),
                description=li.get("description"),
                quantity=li.get("quantity", 1.0),
                unit_price=li.get("unit_price", 0.0),
                amount=li.get("amount", 0.0),
            ))

        count += 1

    db.flush()
    return count


# ---------------------------------------------------------------------------
# Hardcoded line items for each Sales Receipt (keyed by receipt number).
# Amounts must sum exactly to the receipt total from sales_transactions.json.
# ---------------------------------------------------------------------------
_SALES_RECEIPT_LINE_DATA: dict[str, list[tuple[str, str, float, float]]] = {
    # Pye's Cakes — $78.75
    "1011": [
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Maintenance & Repair", "Maintenance & Repair", 1.0, 35.00),
        ("Soil", "2 cubic ft. bag", 1.0, 8.75),
    ],
    # Diego Rodriguez — $140.00
    "1014": [
        ("Trimming", "Tree and Shrub Trimming", 2.0, 35.00),
        ("Maintenance & Repair", "Maintenance & Repair", 2.0, 35.00),
    ],
    # Dylan Sollfrank — $337.50
    "1003": [
        ("Rock Fountain", "Rock Fountain", 1.0, 275.00),
        ("Installation", "Installation of landscape design", 1.0, 62.50),
    ],
    # Kate Whelan — $225.00
    "1008": [
        ("Design", "Custom Design", 3.0, 75.00),
    ],
}


def seed_sales_receipt_records(
    db: Session,
    company_id: int,
    item_map: dict[str, int],
) -> int:
    """Create SalesReceipt + SalesReceiptLine records for every Sales Receipt-type Transaction.

    Must be called AFTER seed_sales_transactions and seed_transaction_lines so all
    Transaction rows are present. Idempotent: skips transactions already linked
    to a SalesReceipt. Each SalesReceipt is linked back to its Transaction via
    transaction_id so the edit/view form can load the full detail.
    """
    from app.models.customer import Customer
    from app.models.sales_receipt import SalesReceipt, SalesReceiptLine
    from app.models.transaction import Transaction

    # Collect transaction IDs already linked to a SalesReceipt (idempotency)
    covered_txn_ids: set[int] = {
        row[0]
        for row in db.query(SalesReceipt.transaction_id)
        .filter(SalesReceipt.company_id == company_id)
        .all()
        if row[0] is not None
    }

    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type == "Sales Receipt",
        )
        .order_by(Transaction.id)
        .all()
    )

    count = 0
    for txn in txns:
        if txn.id in covered_txn_ids:
            continue

        customer_name = txn.payee_name or ""
        if not customer_name and txn.customer_id:
            cust = db.query(Customer).filter(Customer.id == txn.customer_id).first()
            if cust:
                customer_name = cust.display_name or ""

        total = txn.total or 0.0

        sr = SalesReceipt(
            company_id=company_id,
            transaction_id=txn.id,
            customer_id=txn.customer_id,
            customer_name=customer_name,
            receipt_number=txn.txn_number or None,
            receipt_date=txn.txn_date or "",
            status="Paid",
            subtotal=total,
            total=total,
            amount_received=total,
            balance_due=0.0,
            location_of_sale="123 Sierra Way San Pablo, CA 87999",
            message_on_receipt="Thank you for your business and have a great day!",
        )
        db.add(sr)
        db.flush()

        # Link transaction back to this sales receipt
        txn.sales_receipt_id = sr.id if hasattr(txn, "sales_receipt_id") else None

        # Seed line items
        raw = _SALES_RECEIPT_LINE_DATA.get(txn.txn_number or "")
        if raw:
            lines_data = [
                {
                    "item_id": item_map.get(name),
                    "item_name": name,
                    "description": desc,
                    "quantity": qty,
                    "unit_price": price,
                    "amount": round(qty * price, 2),
                }
                for name, desc, qty, price in raw
            ]
        else:
            # Fallback generic line items matching the total
            lines_data = []
            if total >= 275.0:
                remainder = round(total - 275.0, 2)
                lines_data.append({
                    "item_id": item_map.get("Rock Fountain"),
                    "item_name": "Rock Fountain",
                    "description": "Rock Fountain",
                    "quantity": 1.0,
                    "unit_price": 275.0,
                    "amount": 275.0,
                })
                if remainder > 0.005:
                    lines_data.append({
                        "item_id": item_map.get("Installation"),
                        "item_name": "Installation",
                        "description": "Installation of landscape design",
                        "quantity": 1.0,
                        "unit_price": remainder,
                        "amount": remainder,
                    })
            elif total > 0:
                lines_data.append({
                    "item_id": item_map.get("Design"),
                    "item_name": "Design",
                    "description": "Custom Design",
                    "quantity": 1.0,
                    "unit_price": total,
                    "amount": total,
                })

        for j, li in enumerate(lines_data):
            db.add(SalesReceiptLine(
                sales_receipt_id=sr.id,
                line_number=j + 1,
                item_id=li["item_id"],
                item_name=li["item_name"],
                description=li["description"],
                quantity=li["quantity"],
                unit_price=li["unit_price"],
                amount=li["amount"],
                tax=False,
            ))

        count += 1

    db.flush()
    return count


def seed_sales_transactions(
    db: Session,
    company_id: int,
    customer_map: dict[str, int],
) -> int:
    """Seed sales transactions from sales_transactions.json."""
    from app.models.transaction import Transaction

    data = load_json("sales_transactions.json")
    if not data:
        return 0

    count = 0
    for row in data:
        customer_name = row.get("customer", "")
        customer_id = _resolve_customer(customer_name, customer_map)
        txn_type = row.get("type", "Invoice")

        # Estimates are seeded properly by seed_estimate_records (both the
        # estimates table and the linked Transaction). Skip them here to avoid
        # creating orphaned Transaction rows with no Estimate record.
        if txn_type == "Estimate":
            continue

        total = parse_money(row.get("amount", "0"))
        status = row.get("status", "")

        txn_date_str = parse_date(row.get("date", ""))
        # Compute due_date as txn_date + 30 days for non-payment transaction types
        _NO_DUE_DATE_TYPES = {"Payment", "Charge", "Credit"}
        due_date_str: str | None = None
        if txn_type not in _NO_DUE_DATE_TYPES and txn_date_str:
            try:
                from datetime import datetime as _dt, timedelta as _td
                _d = _dt.strptime(txn_date_str, "%Y-%m-%d").date()
                due_date_str = (_d + _td(days=30)).strftime("%Y-%m-%d")
            except ValueError:
                pass

        txn = Transaction(
            company_id=company_id,
            txn_type=txn_type,
            txn_number=row.get("number") or None,
            txn_date=txn_date_str,
            due_date=due_date_str,
            customer_id=customer_id,
            total=total,
            balance_due=_parse_balance_due(row),
            status=status,
            memo=row.get("memo") or None,
            payee_name=customer_name or None,
        )
        db.add(txn)
        count += 1

    db.flush()
    return count


def seed_transaction_lines(
    db: Session,
    company_id: int,
    item_map: dict[str, int],
) -> int:
    """Seed line items for Invoice, Sales Receipt, Estimate, Credit Memo, Charge, and Credit transactions."""
    from app.models.transaction import Transaction, TransactionLine

    existing = db.query(TransactionLine).count()
    if existing > 0:
        print(f"    Transaction lines already seeded ({existing}), skipping")
        return existing

    # Fetch eligible transactions
    eligible_types = ["Invoice", "Sales Receipt", "Estimate", "Credit Memo", "Charge", "Credit"]
    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(eligible_types),
        )
        .order_by(Transaction.id)
        .all()
    )

    # Line item templates: (item_name, description, quantity, unit_price)
    templates: list[tuple[str, str, float, float]] = [
        ("Rock Fountain", "Rock Fountain", 1.0, 275.0),
        ("Pump", "Fountain Pump", 1.0, 12.75),
        ("Concrete", "Concrete for fountain installation", 5.0, 9.50),
        ("Design", "Custom Design", 2.0, 75.0),
        ("Installation", "Installation of landscape design", 3.0, 50.0),
        ("Maintenance & Repair", "Maintenance & Repair", 2.0, 35.0),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.0),
        ("Gardening", "Weekly Gardening Service", 4.0, 25.0),
        ("Sprinkler Heads", "Sprinkler Heads", 10.0, 2.0),
        ("Sprinkler Pipes", "Sprinkler Pipes", 5.0, 4.0),
        ("Soil", "2 cubic ft. bag", 3.0, 10.0),
        ("Pest Control", "Pest Control Services", 1.0, 35.0),
        ("Lighting", "Garden Lighting", 2.0, 50.0),
        ("Rocks", "Garden Rocks", 4.0, 15.0),
        ("Services", "Professional Services", 1.0, 100.0),
    ]
    n = len(templates)

    count = 0
    for i, txn in enumerate(txns):
        # 1–3 lines per transaction, cycling through templates
        num_lines = (i % 3) + 1
        for j in range(num_lines):
            item_name, description, qty, unit_price = templates[(i + j) % n]
            line = TransactionLine(
                transaction_id=txn.id,
                line_number=j + 1,
                item_id=item_map.get(item_name),
                description=description,
                quantity=qty,
                unit_price=unit_price,
                amount=round(qty * unit_price, 2),
            )
            db.add(line)
            count += 1

    db.flush()
    return count


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def run_quickbooks_seed(db: Session) -> None:
    """Run all QuickBooks seed operations in order."""
    # Import sub-module seeders (they import helpers from this file)
    from scripts.seeds.accounts_seeder import (
        seed_accounts,
        seed_bank_routing_numbers,
        seed_categories,
        seed_company,
        seed_customer_types,
        seed_customers,
        seed_employees,
        seed_items,
        seed_payment_methods,
        seed_payment_terms,
        seed_tax_rates,
        seed_terms,
        seed_vendors,
    )
    from scripts.seeds.invoices_seeder import seed_invoice_records
    from scripts.seeds.recurring_seeder import (
        seed_bank_rules,
        seed_recurring_transactions,
    )
    from scripts.seeds.transactions_seeder import (
        seed_bills,
        seed_expenses,
        seed_register_transactions,
        seed_sales_transactions,
        seed_transaction_lines,
    )
    from app.models.transaction import Transaction

    print("\n  [QuickBooks] Seeding company...")
    company_id = seed_company(db)

    # Check if transactions already exist (main idempotency check)
    txn_count = (
        db.query(Transaction)
        .filter(Transaction.company_id == company_id)
        .count()
    )
    if txn_count > 0:
        print(f"  [QuickBooks] Transactions already seeded ({txn_count}), skipping")
        return

    print("  [QuickBooks] Seeding tax rates...")
    seed_tax_rates(db)

    print("  [QuickBooks] Seeding accounts...")
    account_map = seed_accounts(db, company_id)

    print("  [QuickBooks] Seeding customers...")
    customer_map = seed_customers(db, company_id)

    print("  [QuickBooks] Seeding vendors...")
    vendor_map = seed_vendors(db, company_id)

    print("  [QuickBooks] Seeding employees...")
    emp_count = seed_employees(db, company_id)
    print(f"    Seeded {emp_count} employees")

    print("  [QuickBooks] Seeding payment methods...")
    seed_payment_methods(db, company_id)

    print("  [QuickBooks] Seeding payment terms...")
    seed_payment_terms(db, company_id)

    print("  [QuickBooks] Seeding terms...")
    seed_terms(db)

    print("  [QuickBooks] Seeding customer types...")
    seed_customer_types(db)

    print("  [QuickBooks] Seeding bank routing numbers...")
    seed_bank_routing_numbers(db)

    print("  [QuickBooks] Seeding categories...")
    seed_categories(db, company_id)

    print("  [QuickBooks] Seeding items...")
    item_map = seed_items(db, company_id, account_map)

    print("  [QuickBooks] Seeding expense transactions...")
    exp_count = seed_expenses(db, company_id, vendor_map)
    print(f"    Seeded {exp_count} expense transactions")

    print("  [QuickBooks] Seeding bills...")
    bill_count = seed_bills(db, company_id, vendor_map, customer_map)
    print(f"    Seeded {bill_count} bills")

    print("  [QuickBooks] Seeding sales transactions...")
    sales_count = seed_sales_transactions(db, company_id, customer_map)
    print(f"    Seeded {sales_count} sales transactions")

    print("  [QuickBooks] Seeding register transactions...")
    reg_count = seed_register_transactions(db, company_id, account_map, vendor_map, customer_map)
    print(f"    Seeded {reg_count} register transactions")
    print("  [QuickBooks] Seeding transaction lines...")
    lines_count = seed_transaction_lines(db, company_id, item_map)
    print(f"    Seeded {lines_count} transaction lines")

    # Must run AFTER seed_register_transactions so every Invoice-type
    # Transaction (including those created by the register seeder) gets
    # a fully-populated Invoice + InvoiceLine record.
    print("  [QuickBooks] Seeding invoice records (Invoice + InvoiceLine)...")
    inv_count = seed_invoice_records(db, company_id, item_map)
    print(f"    Seeded {inv_count} invoice records")

    print("  [QuickBooks] Seeding estimate records (Estimate + EstimateLine + Transaction)...")
    est_count = seed_estimate_records(db, company_id, customer_map, item_map)
    print(f"    Seeded {est_count} estimate records")

    print("  [QuickBooks] Seeding sales receipt records (SalesReceipt + SalesReceiptLine)...")
    sr_count = seed_sales_receipt_records(db, company_id, item_map)
    print(f"    Seeded {sr_count} sales receipt records")

    print("  [QuickBooks] Seeding recurring transactions...")
    seed_recurring_transactions(db, company_id)

    print("  [QuickBooks] Seeding bank transactions...")
    from scripts.seeds.bank_transaction_generator import seed_bank_transactions

    bank_count = seed_bank_transactions(db)
    print(f"    Seeded {bank_count} bank transactions")

    print("  [QuickBooks] Seeding bank rules...")
    rules_count = seed_bank_rules(db, company_id)
    print(f"    Seeded {rules_count} bank rules")

    from app.models.account import Account
    from app.services.register_sync import recalculate_account_balance
    from app.services.rule_engine import evaluate_rules_for_transactions

    # Rules are seeded after the transactions they target, so nothing has evaluated
    # them yet. Without this pass a fresh database has active rules that were never
    # applied to the matching transactions they were written for.
    ruled_count = evaluate_rules_for_transactions(db, company_id)
    print(f"    Applied bank rules to {ruled_count} transactions")

    # Runs last so every inventory movement is already posted.
    print("  [QuickBooks] Posting inventory opening balances...")
    opening_count = seed_inventory_opening_balance(db, company_id)
    print(f"    Adjusted {opening_count} inventory asset account(s)")

    # Recalculate account balances from register transactions so they stay
    # consistent when sync_register_on_create is called later during saves.
    all_accounts = db.query(Account).filter(Account.company_id == company_id).all()
    for acct in all_accounts:
        recalculate_account_balance(db, acct.id)
    print("  [QuickBooks] Recalculated account balances from register transactions")

    db.commit()
    print("  [QuickBooks] Seed complete!")
