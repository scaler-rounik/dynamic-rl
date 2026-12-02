"""Shared logic for the receivables/payables aging and balance reports."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.report_aging import (
    AgingDetailGroup,
    AgingDetailRow,
    AgingSummaryNode,
    BalanceDetailGroup,
    BalanceDetailRow,
    BalanceSummaryNode,
)

#: Aging bucket names in report order, as the detail reports label their groups.
BUCKET_LABELS: list[str] = ["Current", "1 - 30", "31 - 60", "61 - 90", "91 and over"]
BUCKET_COUNT = len(BUCKET_LABELS)

#: The same buckets as summary column headings, which QBO sets in upper case.
SUMMARY_BUCKET_LABELS: list[str] = [
    "CURRENT",
    "1 - 30",
    "31 - 60",
    "61 - 90",
    "91 AND OVER",
]


def parse_iso(value: str | None) -> str | None:
    """Return `value` if it is an ISO date, else None."""
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def days_past_due(as_of: str, due_date: str | None, txn_date: str) -> int:
    """
    Days elapsed since a transaction fell due, as of the report date.

    QBO ages against the issue date when a transaction carries no due date.
    """
    reference = due_date or txn_date
    try:
        return (
            datetime.strptime(as_of, "%Y-%m-%d")
            - datetime.strptime(reference, "%Y-%m-%d")
        ).days
    except ValueError:
        return 0


def bucket_index(days: int) -> int:
    """Aging column a transaction lands in, given its days past due."""
    if days <= 0:
        return 0
    if days <= 30:
        return 1
    if days <= 60:
        return 2
    if days <= 90:
        return 3
    return 4


def open_transactions(
    db: Session, company_id: int, txn_type: str, as_of: str
) -> list[Transaction]:
    """Unpaid transactions of one type issued on or before `as_of`."""
    return (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type == txn_type,
            Transaction.balance_due > 0,
            Transaction.txn_date <= as_of,
        )
        .order_by(Transaction.txn_date, Transaction.id)
        .all()
    )


def customers_by_parent(
    db: Session, company_id: int
) -> dict[int | None, list[Customer]]:
    """Customers grouped under their parent, each sibling list name-sorted."""
    by_parent: dict[int | None, list[Customer]] = {}
    customers = db.query(Customer).filter(Customer.company_id == company_id).all()
    for customer in customers:
        by_parent.setdefault(customer.parent_id, []).append(customer)
    for siblings in by_parent.values():
        siblings.sort(key=lambda c: (c.display_name or "").lower())
    return by_parent


def vendors_sorted(db: Session, company_id: int) -> list[Vendor]:
    """Vendors in display order. Vendors have no parent/child hierarchy."""
    vendors = db.query(Vendor).filter(Vendor.company_id == company_id).all()
    vendors.sort(key=lambda v: (v.display_name or "").lower())
    return vendors


def _empty_buckets() -> list[float]:
    return [0.0] * BUCKET_COUNT


# --------------------------------------------------------------------------- #
# Aging summary
# --------------------------------------------------------------------------- #


def build_customer_aging_nodes(
    by_parent: dict[int | None, list[Customer]],
    buckets_by_id: dict[int, list[float]],
) -> list[AgingSummaryNode]:
    """Nest customer aging amounts, mirroring the sub-customer hierarchy."""

    def build(customer: Customer) -> AgingSummaryNode | None:
        children: list[AgingSummaryNode] = []
        for child in by_parent.get(customer.id, []):
            built = build(child)
            if built:
                children.append(built)

        own = buckets_by_id.get(customer.id, _empty_buckets())
        rolled = [
            round(own[i] + sum(c.bucket_totals[i] for c in children), 2)
            for i in range(BUCKET_COUNT)
        ]
        if not any(rolled) and not children:
            return None

        return AgingSummaryNode(
            id=customer.id,
            name=customer.display_name or "",
            buckets=[round(v, 2) for v in own],
            bucket_totals=rolled,
            subtotal=round(sum(own), 2),
            total=round(sum(rolled), 2),
            children=children,
        )

    nodes: list[AgingSummaryNode] = []
    for root in by_parent.get(None, []):
        built = build(root)
        if built:
            nodes.append(built)
    return nodes


def build_vendor_aging_nodes(
    vendors: Sequence[Vendor], buckets_by_id: dict[int, list[float]]
) -> list[AgingSummaryNode]:
    """Flat aging rows for vendors, which have no hierarchy."""
    nodes: list[AgingSummaryNode] = []
    for vendor in vendors:
        own = buckets_by_id.get(vendor.id)
        if not own or not any(own):
            continue
        rounded = [round(v, 2) for v in own]
        nodes.append(
            AgingSummaryNode(
                id=vendor.id,
                name=vendor.display_name or "",
                buckets=rounded,
                bucket_totals=rounded,
                subtotal=round(sum(own), 2),
                total=round(sum(own), 2),
                children=[],
            )
        )
    return nodes


def column_totals(nodes: Sequence[AgingSummaryNode]) -> tuple[list[float], float]:
    """Grand totals per bucket across the top-level rows, and their sum."""
    totals = _empty_buckets()
    for node in nodes:
        for i in range(BUCKET_COUNT):
            totals[i] += node.bucket_totals[i]
    rounded = [round(v, 2) for v in totals]
    return rounded, round(sum(rounded), 2)


def aging_buckets_by_owner(
    transactions: Sequence[Transaction], as_of: str, owner: str
) -> dict[int, list[float]]:
    """Open balances split into aging buckets, keyed by customer or vendor id."""
    buckets: dict[int, list[float]] = {}
    for txn in transactions:
        owner_id = txn.customer_id if owner == "customer" else txn.vendor_id
        if owner_id is None:
            continue
        index = bucket_index(days_past_due(as_of, txn.due_date, txn.txn_date))
        row = buckets.setdefault(owner_id, _empty_buckets())
        row[index] += txn.balance_due or 0.0
    return buckets


# --------------------------------------------------------------------------- #
# Aging detail
# --------------------------------------------------------------------------- #


def build_aging_detail_groups(
    transactions: Sequence[Transaction], as_of: str, names: dict[int, str], owner: str
) -> tuple[list[AgingDetailGroup], float]:
    """Bucket every open transaction, keeping only buckets that have rows."""
    by_bucket: dict[int, list[AgingDetailRow]] = {}
    for txn in transactions:
        owner_id = txn.customer_id if owner == "customer" else txn.vendor_id
        days = days_past_due(as_of, txn.due_date, txn.txn_date)
        by_bucket.setdefault(bucket_index(days), []).append(
            AgingDetailRow(
                id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                name=names.get(owner_id) if owner_id is not None else None,
                due_date=txn.due_date,
                past_due=days,
                amount=round(txn.total or 0.0, 2),
                open_balance=round(txn.balance_due or 0.0, 2),
            )
        )

    groups: list[AgingDetailGroup] = []
    for index, label in enumerate(BUCKET_LABELS):
        rows = by_bucket.get(index)
        if not rows:
            continue
        rows.sort(key=lambda r: (r.due_date or r.txn_date, r.id))
        groups.append(
            AgingDetailGroup(
                label=label,
                rows=rows,
                total=round(sum(r.open_balance for r in rows), 2),
            )
        )
    return groups, round(sum(g.total for g in groups), 2)


# --------------------------------------------------------------------------- #
# Balance summary
# --------------------------------------------------------------------------- #


def build_customer_balance_nodes(
    by_parent: dict[int | None, list[Customer]], amounts: dict[int, float]
) -> list[BalanceSummaryNode]:
    """Nest customer open balances, mirroring the sub-customer hierarchy."""

    def build(customer: Customer) -> BalanceSummaryNode | None:
        children: list[BalanceSummaryNode] = []
        for child in by_parent.get(customer.id, []):
            built = build(child)
            if built:
                children.append(built)

        subtotal = round(amounts.get(customer.id, 0.0), 2)
        total = round(subtotal + sum(c.total for c in children), 2)
        if total == 0 and not children:
            return None

        return BalanceSummaryNode(
            id=customer.id,
            name=customer.display_name or "",
            subtotal=subtotal,
            total=total,
            children=children,
        )

    nodes: list[BalanceSummaryNode] = []
    for root in by_parent.get(None, []):
        built = build(root)
        if built:
            nodes.append(built)
    return nodes


def build_vendor_balance_nodes(
    vendors: Sequence[Vendor], amounts: dict[int, float]
) -> list[BalanceSummaryNode]:
    """Flat balance rows for vendors, which have no hierarchy."""
    nodes: list[BalanceSummaryNode] = []
    for vendor in vendors:
        subtotal = round(amounts.get(vendor.id, 0.0), 2)
        if subtotal == 0:
            continue
        nodes.append(
            BalanceSummaryNode(
                id=vendor.id,
                name=vendor.display_name or "",
                subtotal=subtotal,
                total=subtotal,
                children=[],
            )
        )
    return nodes


def open_balances_by_owner(
    transactions: Sequence[Transaction], owner: str
) -> dict[int, float]:
    """Open balance per customer or vendor id."""
    amounts: dict[int, float] = {}
    for txn in transactions:
        owner_id = txn.customer_id if owner == "customer" else txn.vendor_id
        if owner_id is None:
            continue
        amounts[owner_id] = round(
            amounts.get(owner_id, 0.0) + (txn.balance_due or 0.0), 2
        )
    return amounts


# --------------------------------------------------------------------------- #
# Balance detail
# --------------------------------------------------------------------------- #


def detail_rows_by_owner(
    transactions: Sequence[Transaction], as_of: str, owner: str
) -> dict[int, list[BalanceDetailRow]]:
    """Open transactions as detail rows, keyed by customer or vendor id."""
    rows: dict[int, list[BalanceDetailRow]] = {}
    for txn in transactions:
        owner_id = txn.customer_id if owner == "customer" else txn.vendor_id
        if owner_id is None:
            continue
        rows.setdefault(owner_id, []).append(
            BalanceDetailRow(
                id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                due_date=txn.due_date,
                past_due=days_past_due(as_of, txn.due_date, txn.txn_date),
                amount=round(txn.total or 0.0, 2),
                open_balance=round(txn.balance_due or 0.0, 2),
            )
        )
    return rows


def build_customer_detail_groups(
    by_parent: dict[int | None, list[Customer]],
    rows_by_id: dict[int, list[BalanceDetailRow]],
) -> tuple[list[BalanceDetailGroup], float]:
    """Nest detail rows under their customer, keeping the sub-customer tree."""

    def build(customer: Customer) -> BalanceDetailGroup | None:
        children: list[BalanceDetailGroup] = []
        for child in by_parent.get(customer.id, []):
            built = build(child)
            if built:
                children.append(built)

        own = rows_by_id.get(customer.id, [])
        count = len(own) + sum(c.count for c in children)
        if count == 0:
            return None

        subtotal = round(sum(r.open_balance for r in own), 2)
        return BalanceDetailGroup(
            id=customer.id,
            name=customer.display_name or "",
            phone=customer.phone,
            count=count,
            rows=own,
            children=children,
            subtotal=subtotal,
            total=round(subtotal + sum(c.total for c in children), 2),
        )

    groups: list[BalanceDetailGroup] = []
    for root in by_parent.get(None, []):
        built = build(root)
        if built:
            groups.append(built)
    return groups, round(sum(g.total for g in groups), 2)


def build_vendor_detail_groups(
    vendors: Sequence[Vendor], rows_by_id: dict[int, list[BalanceDetailRow]]
) -> tuple[list[BalanceDetailGroup], float]:
    """Flat vendor groups, since vendors have no hierarchy."""
    groups: list[BalanceDetailGroup] = []
    for vendor in vendors:
        own = rows_by_id.get(vendor.id, [])
        if not own:
            continue
        subtotal = round(sum(r.open_balance for r in own), 2)
        groups.append(
            BalanceDetailGroup(
                id=vendor.id,
                name=vendor.display_name or "",
                phone=vendor.phone,
                count=len(own),
                rows=own,
                children=[],
                subtotal=subtotal,
                total=subtotal,
            )
        )
    return groups, round(sum(g.total for g in groups), 2)
