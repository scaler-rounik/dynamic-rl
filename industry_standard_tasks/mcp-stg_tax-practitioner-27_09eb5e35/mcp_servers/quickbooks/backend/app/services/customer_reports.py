"""Customer-grouped reports: Open Invoices and Transaction List by Customer."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import TypeVar

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.customer import Customer
from app.models.transaction import Transaction
from app.schemas.report import (
    CustomerGroup,
    OpenInvoiceRow,
    TimeActivityRow,
    TransactionListRow,
)

#: Either report's row type.
RowT = TypeVar("RowT", OpenInvoiceRow, TransactionListRow, TimeActivityRow)

#: Control account a posting type lands on when the row carries no account_id.
TYPE_CONTROL_ACCOUNT = {
    "Invoice": "Accounts Receivable (A/R)",
    "Credit Memo": "Accounts Receivable (A/R)",
    "Payment": "Accounts Receivable (A/R)",
    "Charge": "Accounts Receivable (A/R)",
    "Refund": "Accounts Receivable (A/R)",
    "Bill": "Accounts Payable (A/P)",
    "Vendor Credit": "Accounts Payable (A/P)",
    "Bill Payment": "Accounts Payable (A/P)",
}

#: Transaction types that never hit the ledger.
NON_POSTING_TYPES = frozenset(
    {
        "Estimate",
        "Purchase Order",
        "Sales Order",
        "Time Charge",
        "Billable Expense Charge",
        "Delayed Charge",
        "Delayed Credit",
    }
)


def derive_term(txn_date: str, due_date: str | None) -> str | None:
    """Infer payment terms from the gap between issue and due date."""
    if not due_date:
        return None
    try:
        days = (
            datetime.strptime(due_date, "%Y-%m-%d")
            - datetime.strptime(txn_date, "%Y-%m-%d")
        ).days
    except ValueError:
        return None
    if days <= 0:
        return "Due on receipt"
    return f"Net {days}"


def format_period(from_date: str, to_date: str) -> str:
    """"January 1-July 30, 2026" for a same-year span."""
    try:
        start = datetime.strptime(from_date, "%Y-%m-%d")
        end = datetime.strptime(to_date, "%Y-%m-%d")
    except ValueError:
        return f"{from_date} - {to_date}"
    if start.year == end.year:
        return f"{start.strftime('%B %-d')}-{end.strftime('%B %-d, %Y')}"
    return f"{start.strftime('%B %-d, %Y')}-{end.strftime('%B %-d, %Y')}"


def format_as_of(as_of: str) -> str:
    try:
        return f"As of {datetime.strptime(as_of, '%Y-%m-%d').strftime('%B %-d, %Y')}"
    except ValueError:
        return f"As of {as_of}"


def _account_names(db: Session, company_id: int) -> dict[int, str]:
    """Account id -> hierarchical name, e.g. "Accounts Receivable (A/R)"."""
    accounts = db.query(Account).filter(Account.company_id == company_id).all()
    by_id = {a.id: a for a in accounts}

    def full_name(account: Account) -> str:
        parts: list[str] = []
        current: Account | None = account
        depth = 0
        while current and depth < 10:
            parts.insert(0, current.display_name or current.name)
            current = by_id.get(current.parent_id) if current.parent_id else None
            depth += 1
        return ":".join(parts)

    return {a.id: full_name(a) for a in accounts}


def _descendants(customer_id: int, by_parent: dict[int | None, list[Customer]]) -> set[int]:
    """A customer plus every sub-customer beneath it."""
    ids = {customer_id}
    stack = [customer_id]
    while stack:
        for child in by_parent.get(stack.pop(), []):
            if child.id not in ids:
                ids.add(child.id)
                stack.append(child.id)
    return ids


def build_customer_groups(
    db: Session,
    company_id: int,
    rows_by_customer: Mapping[int, Sequence[RowT]],
    amounts_by_customer: Mapping[int, float],
    customer_id: int | None,
    place: Callable[[CustomerGroup, Sequence[RowT]], None],
) -> tuple[list[CustomerGroup], float]:
    """
    Nest rows under their customer, mirroring the sub-customer hierarchy.

    `place` files a customer's own rows onto the group, which keeps this walker
    agnostic about which report is being built.
    """
    customers = db.query(Customer).filter(Customer.company_id == company_id).all()
    by_id = {c.id: c for c in customers}

    by_parent: dict[int | None, list[Customer]] = {}
    for customer in customers:
        by_parent.setdefault(customer.parent_id, []).append(customer)
    for siblings in by_parent.values():
        siblings.sort(key=lambda c: (c.display_name or "").lower())

    # Scoping to one customer still shows its parent chain, as QBO does.
    in_scope: set[int] | None = None
    if customer_id is not None:
        in_scope = _descendants(customer_id, by_parent)
        node = by_id.get(customer_id)
        while node and node.parent_id:
            in_scope.add(node.parent_id)
            node = by_id.get(node.parent_id)

    def build(customer: Customer) -> CustomerGroup | None:
        if in_scope is not None and customer.id not in in_scope:
            return None

        children: list[CustomerGroup] = []
        for child in by_parent.get(customer.id, []):
            built = build(child)
            if built:
                children.append(built)

        own_rows: Sequence[RowT] = rows_by_customer.get(customer.id, [])
        subtotal = round(amounts_by_customer.get(customer.id, 0.0), 2)
        total = round(subtotal + sum(c.total for c in children), 2)
        count = len(own_rows) + sum(c.count for c in children)

        if count == 0:
            return None

        group = CustomerGroup(
            id=customer.id,
            name=customer.display_name or "",
            count=count,
            children=children,
            subtotal=subtotal,
            total=total,
        )
        place(group, own_rows)
        return group

    groups: list[CustomerGroup] = []
    for root in by_parent.get(None, []):
        built = build(root)
        if built:
            groups.append(built)

    return groups, round(sum(g.total for g in groups), 2)


def open_invoice_rows(
    db: Session, company_id: int, as_of: str, customer_id: int | None
) -> tuple[dict[int, list[OpenInvoiceRow]], dict[int, float]]:
    """Unpaid invoices issued on or before `as_of`, keyed by customer."""
    query = db.query(Transaction).filter(
        Transaction.company_id == company_id,
        Transaction.txn_type == "Invoice",
        Transaction.balance_due > 0,
        Transaction.txn_date <= as_of,
    )
    if customer_id is not None:
        query = query.filter(Transaction.customer_id == customer_id)

    rows: dict[int, list[OpenInvoiceRow]] = {}
    amounts: dict[int, float] = {}
    for txn in query.order_by(Transaction.txn_date).all():
        if txn.customer_id is None:
            continue
        rows.setdefault(txn.customer_id, []).append(
            OpenInvoiceRow(
                id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                term=derive_term(txn.txn_date, txn.due_date),
                due_date=txn.due_date,
                open_balance=round(txn.balance_due or 0.0, 2),
            )
        )
        amounts[txn.customer_id] = round(
            amounts.get(txn.customer_id, 0.0) + (txn.balance_due or 0.0), 2
        )
    return rows, amounts


def transaction_list_rows(
    db: Session,
    company_id: int,
    from_date: str,
    to_date: str,
    customer_id: int | None,
) -> tuple[dict[int, list[TransactionListRow]], dict[int, float]]:
    """Every transaction in the window, keyed by customer."""
    query = db.query(Transaction).filter(
        Transaction.company_id == company_id,
        Transaction.txn_date >= from_date,
        Transaction.txn_date <= to_date,
    )
    if customer_id is not None:
        query = query.filter(Transaction.customer_id == customer_id)

    names = _account_names(db, company_id)
    rows: dict[int, list[TransactionListRow]] = {}
    amounts: dict[int, float] = {}
    for txn in query.order_by(Transaction.txn_date).all():
        if txn.customer_id is None:
            continue
        account = names.get(txn.account_id) if txn.account_id else None
        if not account:
            # Fall back to the control account the type always posts to.
            account = TYPE_CONTROL_ACCOUNT.get(txn.txn_type) or txn.category
        rows.setdefault(txn.customer_id, []).append(
            TransactionListRow(
                id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                posting="No" if txn.txn_type in NON_POSTING_TYPES else "Yes",
                memo=txn.memo,
                account_full_name=account,
                amount=round(txn.total or 0.0, 2),
            )
        )
        amounts[txn.customer_id] = round(
            amounts.get(txn.customer_id, 0.0) + (txn.total or 0.0), 2
        )
    return rows, amounts
