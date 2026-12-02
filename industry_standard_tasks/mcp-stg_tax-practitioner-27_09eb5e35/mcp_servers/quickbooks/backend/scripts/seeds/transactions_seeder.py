"""Seeders for expense, bill, sales, and register transactions,
plus transaction line items.

Extracted from quickbooks_seed.py to keep files under 800 lines.
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from scripts.seeds.quickbooks_seed import load_json, parse_date, parse_money


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Invoices (simple transaction records)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------

def seed_expenses(
    db: Session,
    company_id: int,
    vendor_map: dict[str, int],
) -> int:
    """Seed expense transactions from expenses.json."""
    from app.models.item import Item
    from app.models.transaction import Transaction, TransactionLine

    data = load_json("expenses.json")
    if not data:
        return 0

    count = 0
    txns_with_category: list[tuple[Transaction, str]] = []
    orders_with_items: list[tuple[Transaction, list[dict[str, str | int]]]] = []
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
        if is_purchase_order and row.get("line_items"):
            orders_with_items.append((txn, row["line_items"]))
        elif category and category != "--Split--":
            txns_with_category.append((txn, category))
        count += 1

    db.flush()

    item_names = {line["item"] for _, lines in orders_with_items for line in lines}
    item_ids = {
        item.name: item.id
        for item in db.query(Item).filter(
            Item.company_id == company_id, Item.name.in_(item_names)
        ).all()
    } if item_names else {}
    for txn, lines in orders_with_items:
        line_total = 0.0
        for line_number, line in enumerate(lines, start=1):
            item_name = str(line["item"])
            if item_name not in item_ids:
                raise ValueError(f"Purchase order seed item {item_name!r} not found")
            quantity = int(line["qty"])
            unit_price = float(line["unit_price"])
            amount = round(quantity * unit_price, 2)
            line_total += amount
            db.add(TransactionLine(
                transaction_id=txn.id,
                line_number=line_number,
                item_id=item_ids[item_name],
                description=str(line["description"]),
                quantity=quantity,
                unit_price=unit_price,
                amount=amount,
            ))
        if round(line_total, 2) != txn.total:
            raise ValueError(f"Purchase order seed lines do not total {txn.total}")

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
    db.flush()

    return count


# ---------------------------------------------------------------------------
# Bills
# ---------------------------------------------------------------------------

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

    count = 0
    all_txns: list[tuple[Transaction, str]] = []
    for row in data:
        vendor_name = row.get("payee", "")
        vendor_id = vendor_map.get(vendor_name)

        txn_date_str = parse_date(row.get("date", ""))

        # Use explicit due_date from JSON if provided; otherwise default to +30 days
        raw_due = row.get("due_date", "")
        due_date_str: str | None = parse_date(raw_due) if raw_due else None
        if not due_date_str and txn_date_str:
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
            memo=row.get("memo") or None,
            class_name=row.get("class_name") or None,
            location=row.get("location") or None,
        )
        db.add(txn)
        # Use mapped category for line items; fall back to vendor-based category
        line_cat = category if category and category != "--Split--" else VENDOR_CATEGORY_MAP.get(vendor_name)
        if line_cat:
            all_txns.append((txn, line_cat))
        count += 1

    db.flush()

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


# ---------------------------------------------------------------------------
# Sales Transactions
# ---------------------------------------------------------------------------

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

        # Estimates are owned by seed_estimate_records, which creates the Estimate,
        # its lines, and the linked Transaction with a correctly sequenced number.
        # Seeding them here too duplicated every estimate in the sales transactions
        # list, and did so under the JSON's "number" field — which is "1001" on all
        # four rows — so each customer got a bogus second No. 1001 posting.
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


# ---------------------------------------------------------------------------
# Register Transactions
# ---------------------------------------------------------------------------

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
    # reference the same refNo are journal/ledger lines, not new invoices --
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
        # canonical invoice are journal/ledger lines -- store as 'Journal' so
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


# ---------------------------------------------------------------------------
# Transaction Lines
# ---------------------------------------------------------------------------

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
        # 1-3 lines per transaction, cycling through templates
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
