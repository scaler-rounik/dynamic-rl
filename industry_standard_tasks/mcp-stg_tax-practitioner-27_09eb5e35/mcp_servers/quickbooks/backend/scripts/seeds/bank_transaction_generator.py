"""Bank transaction seed generator.

Generates realistic bank-feed transactions for Checking, Savings, and
Mastercard accounts using deterministic random data pools.

Pattern: rl_rover-style phased generator with data pools + seeded random.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.bank_transaction import BankTransaction
from app.models.customer import Customer
from app.models.vendor import Vendor

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
RANDOM_SEED = 42
DEFAULT_COMPANY_ID = 1

# ---------------------------------------------------------------------------
# Data Pools
# ---------------------------------------------------------------------------

# Bank descriptions that appear on statements (vendor-side payments)
SPENT_DESCRIPTIONS: list[str] = [
    "A Rental",
    "Hicks Hardware",
    "Norton Lumber",
    "Pam Seitz",
    "Cal Telephone",
    "Chin's Gas and Oil",
    "Bob's Burger Joint",
    "Squeaky Kleen Car Wash",
    "Brosnahan Insurance",
    "Ellis Equipment Rental",
    "PG&E",
    "Hall Properties",
    "National Eye Care",
    "Tania's Nursery",
    "Lee Advertising",
    "Tim Philip Masonry",
    "Travis Waldron",
    "Dianne's Auto Shop",
    "Tony Rondonuwu",
    # Vendor, not a customer — belongs on the payment side so the money_out
    # "Office Supplies Rule" can match it.
    "Books By Bessie",
]

# Bank descriptions for deposits (customer-side)
RECEIVED_DESCRIPTIONS: list[str] = [
    "Amy's Bird Sanctuary",
    "Cool Cars",
    "Diego Rodriguez",
    "Dukes Basketball Camp",
    "Dylan Sollfrank",
    "Freeman Sporting Goods",
    "Geeta Kalapatapu",
    "Jeff's Jalopies",
    "John Melton",
    "Kate Whelan",
    "Mark Cho",
    "Paulsen Medical Supplies",
    "Red Rock Diner",
    "Rondonuwu Fruit & Vegi",
    "Shara Barnett",
    "Sushi by Katsuyuki",
    "Travis Waldron",
    "Wedding Planning by Whitney",
]

# Expense categories (map to chart of accounts)
EXPENSE_CATEGORIES: list[str] = [
    "Equipment Rental",
    "Job Supplies",
    "Legal & Professional Fees",
    "Maintenance and Repair",
    "Meals and Entertainment",
    "Office Supplies",
    "Rent or Lease",
    "Stationery & Printing",
    "Travel",
    "Utilities",
    "Auto",
    "Insurance",
    "Advertising",
]

# Income categories
INCOME_CATEGORIES: list[str] = [
    "Design income",
    "Landscaping Services",
    "Pest Control Services",
    "Services",
    "Sales of Product Income",
    "Uncategorized Income",
]

# Amount ranges by type
SPENT_AMOUNT_RANGES: list[tuple[float, float]] = [
    (25.0, 75.0),
    (75.0, 200.0),
    (200.0, 500.0),
    (500.0, 1200.0),
    (1200.0, 2500.0),
]

RECEIVED_AMOUNT_RANGES: list[tuple[float, float]] = [
    (50.0, 150.0),
    (150.0, 500.0),
    (500.0, 1000.0),
    (1000.0, 2500.0),
    (2500.0, 5000.0),
]

# Weights for amount ranges (lower amounts more frequent)
AMOUNT_WEIGHTS: list[int] = [30, 30, 20, 15, 5]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _random_amount(ranges: list[tuple[float, float]]) -> float:
    """Pick a weighted random amount range, then uniform within it."""
    weights = AMOUNT_WEIGHTS[: len(ranges)]
    low, high = random.choices(ranges, weights=weights, k=1)[0]
    return round(random.uniform(low, high), 2)


def _random_date(start_days_ago: int, end_days_ago: int) -> str:
    """Generate a random date string in MM/DD/YYYY format."""
    start = datetime(2026, 4, 11) - timedelta(days=start_days_ago)
    end = datetime(2026, 4, 11) - timedelta(days=end_days_ago)
    delta = (end - start).days
    if delta <= 0:
        delta = 1
    dt = start + timedelta(days=random.randint(0, delta))
    return dt.strftime("%m/%d/%Y")


def _lookup_account_id(
    db: Session, company_id: int, name: str
) -> int | None:
    """Look up an account ID by name."""
    acct = (
        db.query(Account)
        .filter(Account.company_id == company_id, Account.name == name)
        .first()
    )
    return acct.id if acct else None


def _get_random_customer(db: Session, company_id: int) -> Customer | None:
    """Pick a random customer."""
    customers = (
        db.query(Customer)
        .filter(Customer.company_id == company_id, Customer.is_active.is_(True))
        .all()
    )
    return random.choice(customers) if customers else None


def _get_random_vendor(db: Session, company_id: int) -> Vendor | None:
    """Pick a random vendor."""
    vendors = (
        db.query(Vendor)
        .filter(Vendor.company_id == company_id, Vendor.is_active.is_(True))
        .all()
    )
    return random.choice(vendors) if vendors else None


# ---------------------------------------------------------------------------
# Transaction Generators (per account type)
# ---------------------------------------------------------------------------

def _generate_checking_transactions(
    db: Session, company_id: int, account_id: int
) -> list[BankTransaction]:
    """Generate 25 pending transactions for the Checking account."""
    txns: list[BankTransaction] = []

    # 10 spent (vendor payments)
    for i in range(10):
        desc = random.choice(SPENT_DESCRIPTIONS)
        amount = _random_amount(SPENT_AMOUNT_RANGES)
        vendor = _get_random_vendor(db, company_id)
        category = random.choice(EXPENSE_CATEGORIES)
        has_rule = False
        date = _random_date(90, 0)

        # Some get suggested matches
        match_status = "none"
        match_desc = None
        action = "Post"
        if random.random() < 0.2:
            match_count = random.randint(1, 3)
            match_status = "suggested"
            match_desc = f"{match_count} | Suggested matches found"
            action = "Match"

        txns.append(BankTransaction(
            company_id=company_id,
            account_id=account_id,
            txn_date=date,
            description=desc,
            spent=amount,
            received=None,
            payee_name=None,
            payee_type="vendor",
            vendor_id=None,
            category=category if match_status == "none" else match_desc,
            match_status=match_status,
            match_description=match_desc,
            status="pending",
            action_type=action,
            has_rule=has_rule,
        ))

    # 10 received (customer deposits)
    for i in range(10):
        desc = random.choice(RECEIVED_DESCRIPTIONS)
        amount = _random_amount(RECEIVED_AMOUNT_RANGES)
        category = random.choice(INCOME_CATEGORIES)
        has_rule = False
        date = _random_date(90, 0)

        # Some get auto-matched to deposits
        match_status = "none"
        match_desc = None
        action = "Post"
        if random.random() < 0.25:
            match_status = "matched"
            match_desc = f"Deposit - {date}\n${amount:,.2f}"
            action = "Match"

        txns.append(BankTransaction(
            company_id=company_id,
            account_id=account_id,
            txn_date=date,
            description=desc,
            spent=None,
            received=amount,
            payee_name=None,
            payee_type="customer",
            customer_id=None,
            category=category if match_status == "none" else match_desc,
            match_status=match_status,
            match_description=match_desc,
            status="pending",
            action_type=action,
            has_rule=has_rule,
        ))

    # 5 more mixed to reach 25
    for i in range(5):
        is_spent = random.random() < 0.6
        if is_spent:
            desc = random.choice(SPENT_DESCRIPTIONS)
            amount = _random_amount(SPENT_AMOUNT_RANGES)
            category = random.choice(EXPENSE_CATEGORIES)
            txns.append(BankTransaction(
                company_id=company_id,
                account_id=account_id,
                txn_date=_random_date(60, 0),
                description=desc,
                spent=amount,
                received=None,
                payee_name=None,
                payee_type="vendor",
                vendor_id=None,
                category=category,
                status="pending",
                action_type="Post",
                has_rule=False,
            ))
        else:
            desc = random.choice(RECEIVED_DESCRIPTIONS)
            amount = _random_amount(RECEIVED_AMOUNT_RANGES)
            category = random.choice(INCOME_CATEGORIES)
            txns.append(BankTransaction(
                company_id=company_id,
                account_id=account_id,
                txn_date=_random_date(60, 0),
                description=desc,
                spent=None,
                received=amount,
                payee_name=None,
                payee_type="customer",
                customer_id=None,
                category=category,
                status="pending",
                action_type="Post",
                has_rule=False,
            ))

    return txns


def _generate_savings_transactions(
    db: Session, company_id: int, account_id: int
) -> list[BankTransaction]:
    """Generate 1 pending transaction for the Savings account."""
    return [BankTransaction(
        company_id=company_id,
        account_id=account_id,
        txn_date=_random_date(30, 0),
        description="Interest Payment",
        spent=None,
        received=round(random.uniform(5.0, 50.0), 2),
        payee_name=None,
        payee_type="vendor",
        category="Interest Earned",
        status="pending",
        action_type="Post",
    )]


def _generate_mastercard_transactions(
    db: Session, company_id: int, account_id: int
) -> list[BankTransaction]:
    """Generate 7 pending transactions for the Mastercard account."""
    txns: list[BankTransaction] = []

    for _ in range(7):
        desc = random.choice(SPENT_DESCRIPTIONS)
        amount = _random_amount(SPENT_AMOUNT_RANGES[:3])  # Lower amounts for CC
        vendor = _get_random_vendor(db, company_id)
        category = random.choice(EXPENSE_CATEGORIES)

        txns.append(BankTransaction(
            company_id=company_id,
            account_id=account_id,
            txn_date=_random_date(60, 0),
            description=desc,
            spent=amount,
            received=None,
            payee_name=None,
            payee_type="vendor",
            vendor_id=None,
            category=category,
            status="pending",
            action_type="Post",
            has_rule=False,
        ))

    return txns


def _generate_posted_transactions(
    db: Session, company_id: int, account_id: int, count: int
) -> list[BankTransaction]:
    """Generate already-posted transactions for history."""
    txns: list[BankTransaction] = []

    for _ in range(count):
        is_spent = random.random() < 0.55
        if is_spent:
            desc = random.choice(SPENT_DESCRIPTIONS)
            amount = _random_amount(SPENT_AMOUNT_RANGES)
            txns.append(BankTransaction(
                company_id=company_id,
                account_id=account_id,
                txn_date=_random_date(365, 90),
                description=desc,
                spent=amount,
                received=None,
                payee_name=None,
                payee_type="vendor",
                vendor_id=None,
                category=random.choice(EXPENSE_CATEGORIES),
                status="posted",
                action_type="Post",
                has_rule=False,
                post_method=random.choice(["manual", "auto_match", "auto_category"]),
            ))
        else:
            desc = random.choice(RECEIVED_DESCRIPTIONS)
            amount = _random_amount(RECEIVED_AMOUNT_RANGES)
            txns.append(BankTransaction(
                company_id=company_id,
                account_id=account_id,
                txn_date=_random_date(365, 90),
                description=desc,
                spent=None,
                received=amount,
                payee_name=None,
                payee_type="customer",
                customer_id=None,
                category=random.choice(INCOME_CATEGORIES),
                status="posted",
                action_type="Post",
                has_rule=False,
                post_method=random.choice(["manual", "auto_match", "auto_category"]),
            ))

    return txns


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def seed_bank_transactions(db: Session) -> int:
    """Seed bank transactions for all bank/credit-card accounts.

    Returns the total number of transactions created.
    """
    random.seed(RANDOM_SEED)

    company_id = DEFAULT_COMPANY_ID

    # Check idempotency
    existing = db.query(BankTransaction).filter(
        BankTransaction.company_id == company_id
    ).count()
    if existing > 0:
        print(f"    Bank transactions already seeded ({existing}), skipping")
        return existing

    # Resolve bank account IDs
    checking_id = _lookup_account_id(db, company_id, "Checking")
    savings_id = _lookup_account_id(db, company_id, "Savings")
    mastercard_id = _lookup_account_id(db, company_id, "Mastercard")

    if not checking_id:
        print("    WARNING: Checking account not found, skipping bank txns")
        return 0

    all_txns: list[BankTransaction] = []

    # Phase 1: Pending transactions (visible on banking page)
    print("    Phase 1: Generating pending transactions...")
    all_txns.extend(_generate_checking_transactions(db, company_id, checking_id))

    if savings_id:
        all_txns.extend(_generate_savings_transactions(db, company_id, savings_id))

    if mastercard_id:
        all_txns.extend(
            _generate_mastercard_transactions(db, company_id, mastercard_id)
        )

    # Phase 2: Posted transactions (historical)
    print("    Phase 2: Generating posted transactions...")
    all_txns.extend(
        _generate_posted_transactions(db, company_id, checking_id, 40)
    )
    if savings_id:
        all_txns.extend(
            _generate_posted_transactions(db, company_id, savings_id, 10)
        )
    if mastercard_id:
        all_txns.extend(
            _generate_posted_transactions(db, company_id, mastercard_id, 15)
        )

    # Phase 3: A few excluded transactions
    print("    Phase 3: Generating excluded transactions...")
    for _ in range(3):
        desc = random.choice(SPENT_DESCRIPTIONS + RECEIVED_DESCRIPTIONS)
        is_spent = random.random() < 0.5
        all_txns.append(BankTransaction(
            company_id=company_id,
            account_id=checking_id,
            txn_date=_random_date(180, 30),
            description=desc,
            spent=_random_amount(SPENT_AMOUNT_RANGES) if is_spent else None,
            received=_random_amount(RECEIVED_AMOUNT_RANGES) if not is_spent else None,
            payee_name=None,
            payee_type="vendor" if is_spent else "customer",
            category="Excluded",
            status="excluded",
            action_type="Post",
        ))

    # Persist
    for txn in all_txns:
        db.add(txn)
    db.flush()

    return len(all_txns)
