"""
Sales, expense and accountant activity reports.

`transaction_lines.account_id` is NULL on every row, so there is no line-level
double-entry data to report on. The account association lives instead in
`register_transactions.account_name` (a plain name or a colon path) and in
`transactions.category`. The accountant reports here are therefore built from
register activity, whose register/distribution account pair is the only real
debit-credit information on record. See `debit_credit_coverage`.

The register sign rules are the ones `profit_and_loss.py` established: on a
liability register the expense lands in the `deposit` column, on a bank or
asset register it lands in `payment`.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.company import Company
from app.models.customer import Customer
from app.models.estimate import Estimate
from app.models.invoice import Invoice, InvoiceLine
from app.models.item import Item
from app.models.register_transaction import RegisterTransaction
from app.models.sales_receipt import SalesReceipt, SalesReceiptLine
from app.models.transaction import Transaction, TransactionLine
from app.models.vendor import Vendor
from app.schemas.report_activity import ActivityGroup, ActivityReport, ActivityRow
from app.services.customer_reports import NON_POSTING_TYPES, TYPE_CONTROL_ACCOUNT
from app.services.double_entry import (
    CREDIT_REGISTER_TYPES_WITH_EQUITY,
    sides_by_transaction,
)

DEFAULT_COMPANY_ID = 1

#: Customer transactions that post revenue. Delayed charges and credits
#: ("Charge", "Credit") are non-posting in QBO and are excluded from sales.
SALES_TYPES = frozenset({"Invoice", "Sales Receipt", "Credit Memo", "Refund"})

#: Vendor transactions that record a purchase, rather than settling one.
PURCHASE_TYPES = frozenset(
    {
        "Bill",
        "Expense",
        "Check",
        "Cash Expense",
        "Cash Purchase",
        "Credit Card Expense",
        "Credit Card Charge",
        "Credit Card Credit",
        "Item Receipt",
    }
)

BILL_PAYMENT_TYPES = frozenset(
    {"Bill Payment", "Bill Payment (Check)", "Bill Payment (Credit Card)"}
)

CHECK_TYPES = frozenset({"Check", "Bill Payment (Check)"})

#: Registers money can be deposited into, for Deposit Detail.
DEPOSIT_REGISTER_TYPES = frozenset({"Bank", "Other Current Assets"})

#: The one item type that carries stock, and so a cost of goods sold.
INVENTORY_ITEM_TYPE = "Inventory"


# --------------------------------------------------------------------------
# Lookups
# --------------------------------------------------------------------------


class AccountIndex:
    """Account names, hierarchical paths and the reverse name lookup."""

    def __init__(self, db: Session, company_id: int) -> None:
        accounts = db.query(Account).filter(Account.company_id == company_id).all()
        self._by_id: dict[int, Account] = {a.id: a for a in accounts}
        self.full_names: dict[int, str] = {a.id: self._full(a) for a in accounts}
        self.types: dict[int, str] = {a.id: a.account_type for a in accounts}

        # Plain names first so a colon path always wins on collision.
        lookup: dict[str, int] = {}
        for account in accounts:
            lookup.setdefault((account.display_name or account.name).lower(), account.id)
        for account in accounts:
            lookup[self.full_names[account.id].lower()] = account.id
        self._lookup = lookup

    def _full(self, account: Account) -> str:
        parts: list[str] = []
        current: Account | None = account
        depth = 0
        while current and depth < 10:
            parts.insert(0, current.display_name or current.name)
            current = self._by_id.get(current.parent_id) if current.parent_id else None
            depth += 1
        return ":".join(parts)

    def resolve(self, name: str | None) -> int | None:
        """Account id for a plain name or colon path, or None when unknown."""
        return self._lookup.get(name.lower()) if name else None

    def name_of(self, account_id: int | None) -> str | None:
        return self.full_names.get(account_id) if account_id else None

    def sort_key(self, account_id: int) -> tuple[str, str]:
        """Order accounts by type then hierarchical name, as QBO does."""
        return (self.types.get(account_id, ""), self.full_names.get(account_id, ""))


def company_name(db: Session, company_id: int) -> str:
    company = db.query(Company).filter(Company.id == company_id).first()
    return company.name if company else ""


def customer_names(db: Session, company_id: int) -> dict[int, str]:
    """
    Customer id -> display name, sub-customers qualified by their parent.

    Sub-customers store only their own leaf name ("55 Twin Lane"), but QBO —
    and `transactions.payee_name` — identify them as "Parent:Sub".
    """
    rows = db.query(Customer).filter(Customer.company_id == company_id).all()
    by_id = {c.id: c for c in rows}

    def qualified(customer: Customer) -> str:
        parts: list[str] = []
        current: Customer | None = customer
        depth = 0
        while current and depth < 10:
            parts.insert(0, current.display_name or "")
            current = by_id.get(current.parent_id) if current.parent_id else None
            depth += 1
        return ":".join(parts)

    return {c.id: qualified(c) for c in rows}


def vendor_names(db: Session, company_id: int) -> dict[int, str]:
    rows = db.query(Vendor).filter(Vendor.company_id == company_id).all()
    return {v.id: v.display_name or "" for v in rows}


def vendor_1099_flags(db: Session, company_id: int) -> dict[int, bool]:
    """Vendor id -> whether the vendor's payments are tracked for a 1099."""
    rows = db.query(Vendor).filter(Vendor.company_id == company_id).all()
    return {v.id: bool(v.track_1099) for v in rows}


def item_names(db: Session, company_id: int) -> dict[int, str]:
    rows = db.query(Item).filter(Item.company_id == company_id).all()
    return {i.id: i.name for i in rows}


def inventory_unit_costs(db: Session, company_id: int) -> dict[str, float]:
    """
    Product name -> unit cost, for inventory items only.

    Only stock books a cost of goods sold, so a service item is left out even
    though it records a `cost`: there its value is a billing rate, not the
    cost of anything sold. Products with no cost on file are left out too, so
    the profitability columns stay blank rather than reading as a zero cost.
    """
    return {
        item.name: item.cost
        for item in db.query(Item).filter(Item.company_id == company_id).all()
        if item.item_type == INVENTORY_ITEM_TYPE and item.cost is not None
    }


def estimate_details(db: Session, company_id: int) -> dict[int, Estimate]:
    """Estimate record keyed by the transaction it was written as."""
    return {
        est.transaction_id: est
        for est in db.query(Estimate).filter(Estimate.company_id == company_id).all()
        if est.transaction_id is not None
    }


def period_label(from_date: str | None, to_date: str | None) -> str:
    """"January 1-March 12, 2026", matching the other report headers."""
    if not from_date and not to_date:
        return "All Dates"
    if not from_date:
        return f"Through {to_date}"
    if not to_date:
        return f"Since {from_date}"
    try:
        start = datetime.strptime(from_date, "%Y-%m-%d")
        end = datetime.strptime(to_date, "%Y-%m-%d")
    except ValueError:
        return f"{from_date} - {to_date}"
    if start.year == end.year:
        return f"{start.strftime('%B %-d')}-{end.strftime('%B %-d, %Y')}"
    return f"{start.strftime('%B %-d, %Y')}-{end.strftime('%B %-d, %Y')}"


def shift_days(iso_date: str, days: int) -> str:
    return (datetime.strptime(iso_date, "%Y-%m-%d") + timedelta(days=days)).strftime(
        "%Y-%m-%d"
    )


# --------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------


def _round(value: float) -> float:
    return round(value, 2)


def _sum(rows: Iterable[ActivityRow], field: str) -> float:
    return _round(sum(getattr(row, field) or 0.0 for row in rows))


class Window:
    """
    The date window every activity report shares.

    Used as a FastAPI dependency, so its constructor arguments become the
    `from_date` / `to_date` / `report_period` query parameters. Dates that
    aren't ISO are treated as absent, leaving that end of the window open.
    """

    def __init__(
        self,
        from_date: str | None = None,
        to_date: str | None = None,
        report_period: str = "This year to date",
    ) -> None:
        self.start = self._iso(from_date)
        self.end = self._iso(to_date)
        self.report_period = report_period

    @staticmethod
    def _iso(value: str | None) -> str | None:
        if not value:
            return None
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return None
        return value


def flat_report(
    title: str,
    db: Session,
    window: Window,
    rows: Sequence[ActivityRow],
    total_fields: Sequence[str] = ("amount",),
) -> ActivityReport:
    """A report whose rows sit directly under the header."""
    return ActivityReport(
        title=title,
        company_name=company_name(db, DEFAULT_COMPANY_ID),
        period_label=period_label(window.start, window.end),
        report_period=window.report_period,
        from_date=window.start,
        to_date=window.end,
        grouped=False,
        rows=list(rows),
        totals={field: _sum(rows, field) for field in total_fields},
    )


def build_groups(
    rows: Sequence[ActivityRow],
    key: Callable[[ActivityRow], tuple[str, str]],
    total_fields: Sequence[str] = ("amount",),
    running_balance: bool = False,
) -> list[ActivityGroup]:
    """
    Bucket rows under a heading, preserving the order they arrive in.

    `key` returns the group's (id, name). With `running_balance` each row's
    `balance` is the cumulative amount so far within its own group.
    """
    order: list[tuple[str, str]] = []
    buckets: dict[str, list[ActivityRow]] = {}
    for row in rows:
        group_id, name = key(row)
        if group_id not in buckets:
            buckets[group_id] = []
            order.append((group_id, name))
        buckets[group_id].append(row)

    groups: list[ActivityGroup] = []
    for group_id, name in order:
        members = buckets[group_id]
        if running_balance:
            running = 0.0
            for row in members:
                running += row.amount or 0.0
                row.balance = _round(running)
        groups.append(
            ActivityGroup(
                id=group_id,
                name=name,
                count=len(members),
                rows=members,
                totals={field: _sum(members, field) for field in total_fields},
            )
        )
    return groups


def grouped_report(
    title: str,
    db: Session,
    window: Window,
    groups: Sequence[ActivityGroup],
    total_fields: Sequence[str] = ("amount",),
) -> ActivityReport:
    """A report whose rows nest under customer / vendor / product headings."""
    return ActivityReport(
        title=title,
        company_name=company_name(db, DEFAULT_COMPANY_ID),
        period_label=period_label(window.start, window.end),
        report_period=window.report_period,
        from_date=window.start,
        to_date=window.end,
        grouped=True,
        groups=list(groups),
        totals={
            field: _round(sum(g.totals.get(field, 0.0) for g in groups))
            for field in total_fields
        },
    )


# --------------------------------------------------------------------------
# Transaction sources
# --------------------------------------------------------------------------


def transactions_in(
    db: Session,
    company_id: int,
    from_date: str | None,
    to_date: str | None,
    types: Iterable[str] | None = None,
) -> list[Transaction]:
    """Transactions in the window, oldest first."""
    query = db.query(Transaction).filter(Transaction.company_id == company_id)
    if from_date:
        query = query.filter(Transaction.txn_date >= from_date)
    if to_date:
        query = query.filter(Transaction.txn_date <= to_date)
    if types is not None:
        query = query.filter(Transaction.txn_type.in_(list(types)))
    return query.order_by(Transaction.txn_date, Transaction.id).all()


def registers_in(
    db: Session,
    company_id: int,
    from_date: str | None,
    to_date: str | None,
) -> list[RegisterTransaction]:
    query = db.query(RegisterTransaction).filter(
        RegisterTransaction.company_id == company_id
    )
    if from_date:
        query = query.filter(RegisterTransaction.txn_date >= from_date)
    if to_date:
        query = query.filter(RegisterTransaction.txn_date <= to_date)
    return query.order_by(RegisterTransaction.txn_date, RegisterTransaction.id).all()


def document_registers_in(
    db: Session,
    company_id: int,
    from_date: str | None,
    to_date: str | None,
) -> list[RegisterTransaction]:
    """Register rows for reports that list *documents*, one row per transaction.

    An entry has a row per side (see `app.services.double_entry`), but a cheque
    is one cheque however many accounts it touches. The document's own row is
    the one on the account the transaction was entered on — `Transaction`
    .`account_id` — and the other is its contra. Transactions that name no
    account (an open invoice re-filed onto A/R, say) have only the one row.
    """
    entered_on: dict[int, int | None] = {
        txn_id: account_id
        for txn_id, account_id in db.query(Transaction.id, Transaction.account_id)
        .filter(Transaction.company_id == company_id)
        .all()
    }
    return [
        row
        for row in registers_in(db, company_id, from_date, to_date)
        if row.transaction_id is None
        or entered_on.get(row.transaction_id) in (None, row.account_id)
    ]


def _line_row(
    row_id: str,
    txn_id: int,
    item_name: str | None,
    description: str | None,
    quantity: float | None,
    unit_price: float | None,
    amount: float,
) -> ActivityRow:
    """One document line, before its parent transaction is stamped onto it."""
    return ActivityRow(
        id=row_id,
        txn_id=txn_id,
        product_service=item_name,
        memo=description,
        quantity=quantity,
        rate=unit_price,
        amount=_round(amount),
    )


def sale_line_map(db: Session, company_id: int) -> dict[int, list[ActivityRow]]:
    """
    Item lines keyed by the transaction they belong to.

    Invoices and sales receipts keep their lines in their own tables, linked
    back to `transactions` by `transaction_id`.
    """
    lines: dict[int, list[ActivityRow]] = {}

    invoice_txn: dict[int, int] = {
        inv.id: inv.transaction_id
        for inv in db.query(Invoice).filter(Invoice.company_id == company_id).all()
        if inv.transaction_id is not None
    }
    for inv_line in (
        db.query(InvoiceLine)
        .filter(InvoiceLine.invoice_id.in_(list(invoice_txn)))
        .order_by(InvoiceLine.line_number, InvoiceLine.id)
        .all()
    ):
        txn_id = invoice_txn[inv_line.invoice_id]
        lines.setdefault(txn_id, []).append(
            _line_row(
                f"inv-{inv_line.id}",
                txn_id,
                inv_line.item_name,
                inv_line.description,
                inv_line.quantity,
                inv_line.unit_price,
                inv_line.amount,
            )
        )

    receipt_txn: dict[int, int] = {
        sr.id: sr.transaction_id
        for sr in db.query(SalesReceipt)
        .filter(SalesReceipt.company_id == company_id)
        .all()
        if sr.transaction_id is not None
    }
    for sr_line in (
        db.query(SalesReceiptLine)
        .filter(SalesReceiptLine.sales_receipt_id.in_(list(receipt_txn)))
        .order_by(SalesReceiptLine.line_number, SalesReceiptLine.id)
        .all()
    ):
        txn_id = receipt_txn[sr_line.sales_receipt_id]
        lines.setdefault(txn_id, []).append(
            _line_row(
                f"sr-{sr_line.id}",
                txn_id,
                sr_line.item_name,
                sr_line.description,
                sr_line.quantity,
                sr_line.unit_price,
                sr_line.amount,
            )
        )

    return lines


def purchase_line_map(
    db: Session, company_id: int, items: dict[int, str]
) -> dict[int, list[ActivityRow]]:
    """
    Purchase lines keyed by transaction id.

    `transaction_lines.account_id` is NULL throughout, so the distribution
    account comes from the sibling `category` column instead.
    """
    lines: dict[int, list[ActivityRow]] = {}
    rows = (
        db.query(TransactionLine)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(Transaction.company_id == company_id)
        .order_by(TransactionLine.line_number, TransactionLine.id)
        .all()
    )
    for line in rows:
        lines.setdefault(line.transaction_id, []).append(
            ActivityRow(
                id=f"pline-{line.id}",
                txn_id=line.transaction_id,
                product_service=items.get(line.item_id) if line.item_id else None,
                memo=line.description,
                account=line.category,
                quantity=line.quantity,
                rate=line.unit_price,
                amount=_round(line.amount),
            )
        )
    return lines


def document_register_map(
    db: Session, company_id: int
) -> dict[int, RegisterTransaction]:
    """Transaction id -> the register row that represents the document."""
    return {
        reg.transaction_id: reg
        for reg in document_registers_in(db, company_id, None, None)
        if reg.transaction_id
    }


def register_type_map(db: Session, company_id: int) -> dict[int, str]:
    """
    Transaction id -> the transaction type its register row records.

    Register-backed purchases are stored in `transactions` under the generic
    "Journal" type, so the register is the only place their real type (Expense,
    Check, Bill, Credit Card Charge) survives.
    """
    return {
        txn_id: reg.txn_type
        for txn_id, reg in document_register_map(db, company_id).items()
    }


def cleared_flag(is_reconciled: bool) -> str | None:
    """QBO's Cleared cell: "R" once reconciled, blank until then."""
    return "R" if is_reconciled else None


def yes_no(flag: bool) -> str:
    return "Yes" if flag else "No"


def line_customer_map(db: Session, company_id: int) -> dict[int, tuple[int | None, str | None]]:
    """Transaction line id -> the customer the line was billed to, if any."""
    rows = (
        db.query(TransactionLine)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(Transaction.company_id == company_id)
        .all()
    )
    return {line.id: (line.customer_id, line.customer_name) for line in rows}


def txn_party(
    txn: Transaction, customers: dict[int, str], vendors: dict[int, str]
) -> str | None:
    """Customer, vendor or bare payee name — whichever the transaction carries."""
    if txn.customer_id and txn.customer_id in customers:
        return customers[txn.customer_id]
    if txn.vendor_id and txn.vendor_id in vendors:
        return vendors[txn.vendor_id]
    return txn.payee_name


def txn_account(txn: Transaction, index: AccountIndex) -> str | None:
    """The distribution account a transaction posts against."""
    if txn.category:
        return txn.category
    named = index.name_of(txn.account_id)
    if named:
        return named
    return TYPE_CONTROL_ACCOUNT.get(txn.txn_type)


def posting_flag(txn_type: str) -> str:
    return "No" if txn_type in NON_POSTING_TYPES else "Yes"


# --------------------------------------------------------------------------
# Ledger postings (accountant reports)
# --------------------------------------------------------------------------


@dataclass
class Posting:
    """One side of a register entry, expressed as a debit or a credit."""

    txn_id: int | None
    txn_date: str
    txn_type: str
    txn_number: str | None
    name: str | None
    memo: str | None
    account_id: int
    account: str
    #: Positive debits the account, negative credits it.
    signed: float
    #: The account on the other side of the entry, when the row names one.
    split: str | None = None

    @property
    def debit(self) -> float | None:
        return _round(self.signed) if self.signed > 0 else None

    @property
    def credit(self) -> float | None:
        return _round(-self.signed) if self.signed < 0 else None


def ledger_postings(
    db: Session,
    company_id: int,
    from_date: str | None,
    to_date: str | None,
    index: AccountIndex,
) -> list[Posting]:
    """
    Turn register rows into signed account postings.

    A register row names two accounts: the register it lives on and the
    distribution account in `account_name`. Following `profit_and_loss.py`,
    the distribution account is debited by `payment - deposit` on a debit
    register and by `deposit - payment` on a liability register; the register
    account takes the opposite side.

    Where the distribution account is itself a balance-sheet account, the entry
    now holds a real row of its own (see `app.services.double_entry`), and that
    row posts its own side. Synthesising the contra as well would count the
    entry twice, so it is synthesised only when no row carries it — which is
    still the case for every income and expense account, none of which host a
    register.

    Rows whose `account_name` is `-Split-`, or that name the register account
    itself, yield a single posting only: there is no second account to book
    against.
    """
    rows = registers_in(db, company_id, from_date, to_date)
    on_file = sides_by_transaction(rows)

    postings: list[Posting] = []
    for reg in rows:
        raw = (reg.payment or 0.0) - (reg.deposit or 0.0)
        if index.types.get(reg.account_id) in CREDIT_REGISTER_TYPES_WITH_EQUITY:
            raw = -raw
        if raw == 0:
            continue

        distribution_id = index.resolve(reg.account_name)
        register_name = index.full_names.get(reg.account_id, "")
        distribution_name = (
            index.full_names.get(distribution_id) if distribution_id else None
        ) or reg.account_name

        def make(
            account_id: int, signed: float, reg: RegisterTransaction, split: str | None
        ) -> Posting:
            return Posting(
                txn_id=reg.transaction_id,
                txn_date=reg.txn_date,
                txn_type=reg.txn_type,
                txn_number=reg.ref_no,
                name=reg.payee,
                memo=reg.memo,
                account_id=account_id,
                account=index.full_names.get(account_id, ""),
                signed=_round(signed),
                split=split if split != index.full_names.get(account_id) else None,
            )

        if distribution_id is not None and distribution_id != reg.account_id:
            sides: set[int] = (
                on_file.get(reg.transaction_id, set())
                if reg.transaction_id is not None
                else set()
            )
            if distribution_id not in sides:
                postings.append(make(distribution_id, raw, reg, register_name))
        postings.append(make(reg.account_id, -raw, reg, distribution_name))

    return postings


def debit_credit_coverage(db: Session, company_id: int) -> dict[str, float]:
    """
    How much of the ledger the register-derived postings actually cover.

    Exposed for diagnostics: `transactions` without a register row contribute
    no debit/credit information at all.
    """
    total = db.query(Transaction).filter(Transaction.company_id == company_id).count()
    covered = (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .count()
    )
    index = AccountIndex(db, company_id)
    postings = ledger_postings(db, company_id, None, None, index)
    debits = _round(sum(p.signed for p in postings if p.signed > 0))
    credits = _round(-sum(p.signed for p in postings if p.signed < 0))
    return {
        "transactions": float(total),
        "register_rows": float(covered),
        "debits": debits,
        "credits": credits,
        "out_of_balance": _round(debits - credits),
    }


def posting_row(row_id: str, posting: Posting, with_account: bool = True) -> ActivityRow:
    """An ActivityRow for one ledger posting."""
    return ActivityRow(
        id=row_id,
        txn_id=posting.txn_id,
        txn_date=posting.txn_date,
        txn_type=posting.txn_type,
        txn_number=posting.txn_number,
        name=posting.name,
        memo=posting.memo,
        account=posting.account if with_account else None,
        split=posting.split,
        amount=posting.signed,
        debit=posting.debit,
        credit=posting.credit,
    )


def postings_by_account(
    postings: Sequence[Posting], prefix: str
) -> list[ActivityGroup]:
    """
    Group postings under their account heading, carrying a running balance.

    The account is the heading, so rows drop their own account cell.
    """
    order: list[str] = []
    buckets: dict[str, list[ActivityRow]] = {}
    for i, posting in enumerate(postings):
        if posting.account not in buckets:
            buckets[posting.account] = []
            order.append(posting.account)
        buckets[posting.account].append(
            posting_row(f"{prefix}-{i}", posting, with_account=False)
        )

    groups: list[ActivityGroup] = []
    for account in order:
        members = buckets[account]
        running = 0.0
        for row in members:
            running += row.amount or 0.0
            row.balance = _round(running)
        groups.append(
            ActivityGroup(
                id=account,
                name=account,
                count=len(members),
                rows=members,
                # Debits and credits stay on the rows; the account's own line
                # reports its net movement, which is what the column shows.
                totals={"amount": _sum(members, "amount")},
            )
        )
    return groups
