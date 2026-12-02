"""Tax summary figures for the Business Tax screens (FR-084).

Everything here is derived from the company's own books: posted transactions
supply the "reviewed" figures, un-actioned bank feed rows supply "to review",
and the mileage feature supplies the vehicle deduction. Buckets the app has no
data model for (home office, healthcare, business assets) report zero rather
than being faked.
"""

from __future__ import annotations

from typing import TypedDict

from sqlalchemy.orm import Session

from app import clock
from app.api.mileage import FALLBACK_RATE as FALLBACK_MILEAGE_RATE
from app.api.mileage import STANDARD_RATES as STANDARD_MILEAGE_RATES
from app.models.account import Account
from app.models.bank_transaction import BankTransaction
from app.models.mileage import MileageEntry
from app.models.transaction import Transaction, TransactionLine

INCOME_TXN_TYPES = ["Invoice", "Sales Receipt", "Payment", "Credit Memo", "Refund Receipt"]
EXPENSE_TXN_TYPES = [
    "Expense", "Bill", "Check", "Cash Expense", "Credit Card Expense",
    "Vendor Credit", "Bill Payment",
]

#: Bank-feed rows still awaiting a decision feed the "to review" figures.
UNREVIEWED_BANK_STATUS = "pending"

#: Schedule C lines in the order the reference lists them, mapped to the
#: chart-of-accounts names in this company's books.
SCHEDULE_C_LINES: list[tuple[str, tuple[str, ...]]] = [
    ("Cost of sales or goods sold", ("Cost of Goods Sold", "Cost of Labor", "Purchases")),
    ("Advertising", ("Advertising", "Promotional")),
    ("Commissions", ("Commissions & fees",)),
    ("Communication", ("Telephone",)),
    ("Contract labor", ()),
    ("Depreciation", ()),
    ("Employee benefit programs", ("Workers Compensation",)),
    ("Equipment rent and lease", ("Equipment Rental", "Equipment Rental (Job)", "Job Expenses:Equipment Rental")),
    ("Insurance", ("Insurance",)),
    ("Interest paid", ()),
    ("Legal and professional services", ("Legal & Professional Fees", "Accounting", "Bookkeeper", "Lawyer")),
    ("Materials & Supplies", (
        "Job Materials:Decks and Patios", "Job Materials:Expenses",
        "Job Materials:Fountain and Garden Lighting", "Job Materials:Plants and Soil",
        "Job Materials:Sprinklers and Drip Systems", "Job Expenses:Installation",
        "Fountain and Garden Lighting",
    )),
    ("Meals", ("Meals and Entertainment", "Travel Meals")),
    ("Office expenses", ("Office Expenses", "Stationery & Printing")),
    ("Other business expenses", ("Miscellaneous", "Bank Charges", "Dues & Subscriptions", "Disposal Fees", "Permits")),
    ("Rent and lease (business bldg/land)", ("Rent or Lease",)),
    ("Repairs and maintenance", (
        "Building Repairs", "Computer Repairs", "Equipment Repairs", "Maintenance and Repairs",
        "Maintenance and Repair:Expenses", "Job Expenses:Maintenance and Repairs",
    )),
    ("Taxes and licenses", ("Taxes & Licenses",)),
    ("Travel expenses", ("Travel",)),
    ("Utilities", ("Utilities",)),
    ("Wages", ()),
    ("Uncategorized", ("Uncategorized Expense", "Ask My Accountant", "Job Expenses")),
]

#: Accounts that belong to the vehicle card rather than a Schedule C line —
#: claiming standard mileage and actual car costs together is not allowed.
VEHICLE_ACCOUNTS = ("Automobile", "Fuel")

#: Only half of meal spending is deductible; uncategorised spend earns nothing
#: until it is assigned an account.
HALF_DEDUCTIBLE = {"Meals"}
NON_DEDUCTIBLE = {"Uncategorized"}

class ScheduleCRowDict(TypedDict):
    label: str
    spending: float
    deduction: float


class DetailRowDict(TypedDict):
    """CATEGORY / SPENDING / DEDUCTION row; deduction is None where the figure
    depends on the tax profile rather than the books."""

    label: str
    spending: float
    deduction: float | None


class AssetRowDict(TypedDict):
    label: str
    asset_type: str
    cost: float


#: Self-employment tax: 92.35% of profit is subject to 15.3% (12.4% + 2.9%).
SE_TAXABLE_SHARE = 0.9235
SS_RATE = 0.124
MEDICARE_RATE = 0.029


def _year_bounds(tax_year: int) -> tuple[str, str]:
    return f"{tax_year:04d}-01-01", f"{tax_year:04d}-12-31"


def _reviewed_totals(db: Session, company_id: int, tax_year: int) -> tuple[float, float]:
    """(income, deductions) from posted transactions."""
    start, end = _year_bounds(tax_year)
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(INCOME_TXN_TYPES + EXPENSE_TXN_TYPES),
            Transaction.txn_date >= start,
            Transaction.txn_date <= end,
        )
        .all()
    )
    income = sum(t.total for t in rows if t.txn_type in INCOME_TXN_TYPES)
    deductions = sum(abs(t.total) for t in rows if t.txn_type in EXPENSE_TXN_TYPES)
    return round(income, 2), round(deductions, 2)


def _to_review_totals(db: Session, company_id: int, tax_year: int) -> tuple[float, float]:
    """(income, deductions) sitting in the bank feed, not yet actioned.

    NB: bank_transactions.txn_date is MM/DD/YYYY, unlike transactions.txn_date
    (YYYY-MM-DD), so the year is matched on the suffix rather than a range.
    """
    rows = (
        db.query(BankTransaction)
        .filter(
            BankTransaction.company_id == company_id,
            BankTransaction.status == UNREVIEWED_BANK_STATUS,
            BankTransaction.txn_date.like(f"%/{tax_year:04d}"),
        )
        .all()
    )
    income = sum(r.received or 0 for r in rows)
    spending = sum(r.spent or 0 for r in rows)
    return round(income, 2), round(spending, 2)


def _vehicle_deduction(db: Session, company_id: int, tax_year: int) -> float:
    """Standard-mileage deduction for the year, from the Mileage feature."""
    start, end = _year_bounds(tax_year)
    rows = (
        db.query(MileageEntry)
        .filter(
            MileageEntry.company_id == company_id,
            MileageEntry.trip_date >= start,
            MileageEntry.trip_date <= end,
            MileageEntry.purpose == "business",
            MileageEntry.status != "automatic",
        )
        .all()
    )
    return round(sum(e.amount or 0 for e in rows), 2)


def _schedule_c(
    db: Session, company_id: int, tax_year: int
) -> tuple[list[ScheduleCRowDict], float, float, float]:
    """Schedule C rows plus (rows, spending_subtotal, deduction_subtotal, vehicle_spending)."""
    start, end = _year_bounds(tax_year)
    rows = (
        db.query(TransactionLine.category, TransactionLine.amount)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(EXPENSE_TXN_TYPES),
            Transaction.txn_date >= start,
            Transaction.txn_date <= end,
        )
        .all()
    )

    by_account: dict[str, float] = {}
    for category, amount in rows:
        key = (category or "").strip() or "Uncategorized Expense"
        by_account[key] = by_account.get(key, 0.0) + abs(amount or 0)

    vehicle_spending = round(
        sum(v for k, v in by_account.items() if k in VEHICLE_ACCOUNTS), 2
    )

    mapped: set[str] = set(VEHICLE_ACCOUNTS)
    out: list[ScheduleCRowDict] = []
    for label, accounts in SCHEDULE_C_LINES:
        spending = sum(by_account.get(a, 0.0) for a in accounts)
        mapped.update(accounts)
        if label in NON_DEDUCTIBLE:
            deduction = 0.0
        elif label in HALF_DEDUCTIBLE:
            deduction = spending / 2
        else:
            deduction = spending
        out.append(
            ScheduleCRowDict(
                label=label,
                spending=round(spending, 2),
                deduction=round(deduction, 2),
            )
        )

    # Anything the map missed lands in Uncategorized so the subtotal still ties
    # out to the books rather than silently dropping spend.
    leftover = round(sum(v for k, v in by_account.items() if k not in mapped), 2)
    if leftover:
        for row in out:
            if row["label"] == "Uncategorized":
                row["spending"] = round(row["spending"] + leftover, 2)

    return (
        out,
        round(sum(r["spending"] for r in out), 2),
        round(sum(r["deduction"] for r in out), 2),
        vehicle_spending,
    )


#: Actual-expense rows the reference lists under Vehicle expenses, mapped onto
#: our chart of accounts. Rows with no matching account always read $0.
VEHICLE_ACTUAL_LINES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Gas and fuel", ("Fuel",)),
    ("Other vehicle expenses", ("Automobile",)),
    ("Parking and tolls", ("Parking and Tolls",)),
    ("Vehicle insurance", ("Vehicle Insurance",)),
    ("Vehicle lease", ("Vehicle Lease",)),
    ("Vehicle loan interest", ("Vehicle Loan Interest",)),
    ("Vehicle registration", ("Vehicle Registration",)),
    ("Vehicle repairs", ("Vehicle Repairs",)),
    ("Wash and road services", ("Wash and Road Services",)),
)

#: Regular-method home-office rows. We hold no home-office data, so these stay
#: at zero until the company records a home office.
HOME_OFFICE_LINES: tuple[str, ...] = (
    "Homeowner/rental insurance",
    "Mortgage interest (home office)",
    "Other home office expenses",
    "Property tax (home office)",
    "Rent and lease (home office)",
    "Repairs and maintenance (home office)",
    "Utilities (home office)",
)

HOME_OFFICE_RATE = 5.0

HEALTHCARE_LINES: tuple[str, ...] = (
    "Health insurance premium",
    "Health Savings Account contribution",
)


def _expense_by_account(db: Session, company_id: int, tax_year: int) -> dict[str, float]:
    """Expense spend for the year keyed by the account name on the line."""
    start, end = _year_bounds(tax_year)
    rows = (
        db.query(TransactionLine.category, TransactionLine.amount)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(EXPENSE_TXN_TYPES),
            Transaction.txn_date >= start,
            Transaction.txn_date <= end,
        )
        .all()
    )
    out: dict[str, float] = {}
    for category, amount in rows:
        key = (category or "").strip() or "Uncategorized Expense"
        out[key] = out.get(key, 0.0) + abs(amount or 0)
    return out


def _business_miles(db: Session, company_id: int, tax_year: int) -> tuple[float, float]:
    """(miles, deduction) from reviewed business trips in the year."""
    start, end = _year_bounds(tax_year)
    rows = (
        db.query(MileageEntry)
        .filter(
            MileageEntry.company_id == company_id,
            MileageEntry.trip_date >= start,
            MileageEntry.trip_date <= end,
            MileageEntry.purpose == "business",
            MileageEntry.status != "automatic",
        )
        .all()
    )
    miles = round(sum(e.distance or 0.0 for e in rows), 1)
    return miles, round(sum(e.amount or 0 for e in rows), 2)


def _vehicle_detail(
    db: Session, company_id: int, tax_year: int, by_account: dict[str, float]
) -> dict[str, object]:
    """Standard-mileage and actual-expense breakdowns for Vehicle expenses.

    We deduct on standard mileage, so the actual-expense column is informational
    and its deduction stays at zero until a business-use share is recorded.
    """
    miles, mileage_deduction = _business_miles(db, company_id, tax_year)
    rate = STANDARD_MILEAGE_RATES.get(tax_year, FALLBACK_MILEAGE_RATE)
    parking = round(by_account.get("Parking and Tolls", 0.0), 2)

    actual_rows: list[DetailRowDict] = [
        DetailRowDict(
            label=label,
            spending=round(sum(by_account.get(a, 0.0) for a in accounts), 2),
            deduction=0.0,
        )
        for label, accounts in VEHICLE_ACTUAL_LINES
    ]
    actual_spending = round(sum(r["spending"] for r in actual_rows), 2)

    return {
        "spending": actual_spending,
        "deduction": mileage_deduction,
        "standard": {
            "vehicle_label": "My vehicle",
            "miles": miles,
            "rate": rate,
            "mileage_deduction": mileage_deduction,
            "parking_and_tolls": parking,
            "subtotal": round(mileage_deduction + parking, 2),
        },
        "actual": {
            "rows": actual_rows,
            "spending_subtotal": actual_spending,
            "deduction_subtotal": 0.0,
        },
    }


def _home_office_detail(by_account: dict[str, float]) -> dict[str, object]:
    """Home office is not tracked yet, so every figure derives from zero area."""
    rows: list[DetailRowDict] = [
        DetailRowDict(
            label=label, spending=round(by_account.get(label, 0.0), 2), deduction=0.0
        )
        for label in HOME_OFFICE_LINES
    ]
    return {
        "deduction": 0.0,
        "simplified": {"square_feet": 0.0, "rate": HOME_OFFICE_RATE, "subtotal": 0.0},
        "regular": {
            "rows": rows,
            "actual_subtotal": round(sum(r["spending"] for r in rows), 2),
            "standard_subtotal": 0.0,
        },
    }


def _healthcare_detail(by_account: dict[str, float]) -> dict[str, object]:
    """Premiums and HSA spend; the deduction needs the tax profile, hence None."""
    rows: list[DetailRowDict] = [
        DetailRowDict(
            label=label, spending=round(by_account.get(label, 0.0), 2), deduction=None
        )
        for label in HEALTHCARE_LINES
    ]
    return {
        "deduction": 0.0,
        "rows": rows,
        "spending_subtotal": round(sum(r["spending"] for r in rows), 2),
        "deduction_subtotal": 0.0,
    }


def _business_assets(db: Session, company_id: int) -> dict[str, object]:
    """Fixed-asset accounts and their cost. Depreciation sub-accounts are the
    contra side of the asset, so they are excluded from the cost subtotal."""
    accounts = (
        db.query(Account)
        .filter(
            Account.company_id == company_id,
            Account.account_type == "Fixed Assets",
            Account.is_active.is_(True),
        )
        .order_by(Account.id)
        .all()
    )
    by_parent: dict[int, float] = {}
    for acct in accounts:
        if (acct.detail_type or "") == "Accumulated Depreciation":
            continue
        parent = acct.parent_id or acct.id
        by_parent[parent] = by_parent.get(parent, 0.0) + (acct.balance or 0.0)

    rows: list[AssetRowDict] = [
        AssetRowDict(
            label=acct.name,
            asset_type=acct.detail_type or "Other",
            cost=round(by_parent.get(acct.id, 0.0), 2),
        )
        for acct in accounts
        if not acct.is_sub_account
    ]
    return {"rows": rows, "subtotal": round(sum(r["cost"] for r in rows), 2)}


def build_tax_summary(db: Session, company_id: int, tax_year: int) -> dict[str, object]:
    """Everything both Tax summary tabs render."""
    reviewed_income, reviewed_deductions = _reviewed_totals(db, company_id, tax_year)
    income_to_review, deductions_to_review = _to_review_totals(db, company_id, tax_year)
    sched_rows, spend_subtotal, deduction_subtotal, _vehicle_spending = _schedule_c(
        db, company_id, tax_year
    )
    vehicle_deduction = _vehicle_deduction(db, company_id, tax_year)
    by_account = _expense_by_account(db, company_id, tax_year)
    vehicle = _vehicle_detail(db, company_id, tax_year, by_account)
    home_office = _home_office_detail(by_account)
    healthcare = _healthcare_detail(by_account)

    current_deductions = round(deduction_subtotal + vehicle_deduction, 2)
    taxable_profit = round(reviewed_income - current_deductions, 2)

    # Self-employment tax only applies to a positive profit.
    se_base = round(max(taxable_profit, 0.0) * SE_TAXABLE_SHARE, 2)
    social_security = round(se_base * SS_RATE, 2)
    medicare = round(se_base * MEDICARE_RATE, 2)

    now = clock.now()
    period_label = (
        "JAN 1 - PRESENT" if now.year == tax_year else f"JAN 1 - DEC 31, {tax_year}"
    )

    return {
        "tax_year": tax_year,
        "period_label": period_label,
        "accounting_method": "Accrual",
        "income": {
            "total": reviewed_income,
            "reviewed": reviewed_income,
            "to_review": income_to_review,
        },
        "deductions": {
            "total": current_deductions,
            "reviewed": deduction_subtotal,
            "to_review": deductions_to_review,
            "vehicle": vehicle_deduction,
            "home_office": 0.0,
        },
        "taxable_profit": taxable_profit,
        "transaction_deductions": {
            "total": deduction_subtotal,
            "rows": sched_rows,
            "spending_subtotal": spend_subtotal,
            "deduction_subtotal": deduction_subtotal,
            "unreviewed_count": _pending_count(db, company_id, tax_year),
        },
        "vehicle": vehicle,
        "home_office": home_office,
        "healthcare": healthcare,
        "business_assets": _business_assets(db, company_id),
        "estimate": {
            "business_profit": max(taxable_profit, 0.0),
            "self_employment_tax": round(social_security + medicare, 2),
            "social_security": social_security,
            "medicare": medicare,
            "income_tax": 0.0,
            "total_estimated_payment": round(social_security + medicare, 2),
            "payments_made": 0.0,
        },
    }


def _pending_count(db: Session, company_id: int, tax_year: int) -> int:
    """Spend rows awaiting review — drives "Claim N new deductions"."""
    return (
        db.query(BankTransaction)
        .filter(
            BankTransaction.company_id == company_id,
            BankTransaction.status == UNREVIEWED_BANK_STATUS,
            BankTransaction.txn_date.like(f"%/{tax_year:04d}"),
            BankTransaction.spent.isnot(None),
        )
        .count()
    )
