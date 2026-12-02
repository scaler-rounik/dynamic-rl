"""The Audit Log: when each record was created and last changed.

QBO records an event per user action. This app keeps no event stream, but every
row carries `created_at`/`updated_at`, so the log is derived from those: a row
yields an "Added" event, plus a "Changed" event when it has been touched since.
Nothing here is inferred beyond what those two timestamps state.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.customer import Customer
from app.models.employee import Employee
from app.models.item import Item
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.report_audit_log import AuditLogEntry

ADDED = "Added"
CHANGED = "Changed"

#: Event groups the filter offers, matching QBO's split.
TRANSACTIONS = "Transactions"
LISTS = "Lists"


@dataclass(frozen=True)
class _Record:
    """A row reduced to what the log needs."""

    entity: str
    name: str | None
    created_at: datetime | None
    updated_at: datetime | None
    category: str
    transaction_id: int | None = None
    txn_type: str | None = None


def _transactions(db: Session, company_id: int) -> list[_Record]:
    customers: dict[int, str] = {
        row[0]: row[1]
        for row in db.query(Customer.id, Customer.display_name)
        .filter(Customer.company_id == company_id)
        .all()
    }
    vendors: dict[int, str] = {
        row[0]: row[1]
        for row in db.query(Vendor.id, Vendor.display_name)
        .filter(Vendor.company_id == company_id)
        .all()
    }

    records: list[_Record] = []
    for txn in (
        db.query(Transaction).filter(Transaction.company_id == company_id).all()
    ):
        name = (
            (customers.get(txn.customer_id) if txn.customer_id else None)
            or (vendors.get(txn.vendor_id) if txn.vendor_id else None)
            or txn.payee_name
        )
        records.append(
            _Record(
                entity=txn.txn_type,
                name=name,
                created_at=txn.created_at,
                updated_at=txn.updated_at,
                category=TRANSACTIONS,
                transaction_id=txn.id,
                txn_type=txn.txn_type,
            )
        )
    return records


def _lists(db: Session, company_id: int) -> list[_Record]:
    records: list[_Record] = []

    def collect(
        rows: list[Any], entity: str, name_of: Callable[[Any], str | None]
    ) -> None:
        for row in rows:
            name = name_of(row)
            records.append(
                _Record(
                    entity=entity,
                    name=name,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    category=LISTS,
                )
            )

    collect(
        db.query(Customer).filter(Customer.company_id == company_id).all(),
        "Customer",
        lambda row: row.display_name,
    )
    collect(
        db.query(Vendor).filter(Vendor.company_id == company_id).all(),
        "Vendor",
        lambda row: row.display_name,
    )
    collect(
        db.query(Employee).filter(Employee.company_id == company_id).all(),
        "Employee",
        lambda row: row.display_name,
    )
    collect(
        db.query(Item).filter(Item.company_id == company_id).all(),
        "Product/Service",
        lambda row: row.name,
    )
    collect(
        db.query(Account).filter(Account.company_id == company_id).all(),
        "Account",
        lambda row: row.display_name or row.name,
    )
    return records


def build_entries(
    db: Session,
    company_id: int,
    user: str,
    from_date: str | None = None,
    to_date: str | None = None,
    category: str | None = None,
    search: str | None = None,
    user_filter: str | None = None,
    transaction_id: int | None = None,
    name: str | None = None,
) -> list[AuditLogEntry]:
    """Every audit event, newest first, within the given bounds."""
    records = []
    if category in (None, TRANSACTIONS):
        records.extend(_transactions(db, company_id))
    if category in (None, LISTS):
        records.extend(_lists(db, company_id))

    # The drill-down opens on one record: either a transaction or a contact.
    # Narrowed before the events are built, so both its Added and Changed
    # entries survive.
    if transaction_id is not None:
        records = [r for r in records if r.transaction_id == transaction_id]
    elif name:
        records = [r for r in records if r.name == name]

    entries: list[AuditLogEntry] = []
    for record in records:
        if record.created_at is not None:
            entries.append(_entry(record, ADDED, record.created_at, user))
        # Equal timestamps mean the row has never been edited.
        if (
            record.updated_at is not None
            and record.created_at is not None
            and record.updated_at > record.created_at
        ):
            entries.append(_entry(record, CHANGED, record.updated_at, user))

    needle = (search or "").strip().lower()
    entries = [
        entry
        for entry in entries
        if (from_date is None or entry.date >= from_date)
        and (to_date is None or entry.date <= to_date)
        and (user_filter is None or entry.user == user_filter)
        and (
            not needle
            or needle
            in f"{entry.event_prefix} {entry.event_link} {entry.event_suffix} "
            f"{entry.user}".lower()
        )
    ]
    entries.sort(key=lambda entry: entry.changed_at, reverse=True)
    return entries


def _entry(record: _Record, event: str, when: datetime, user: str) -> AuditLogEntry:
    """
    One event, phrased the way QBO phrases it: verb, linked entity, then the
    party it concerns — "Added Invoice to Amy's Bird Sanctuary".
    """
    return AuditLogEntry(
        changed_at=when.isoformat(sep=" ", timespec="seconds"),
        date=when.date().isoformat(),
        user=user,
        event_prefix=event,
        event_link=record.entity,
        event_suffix=f"to {record.name}" if record.name else "",
        category=record.category,
        transaction_id=record.transaction_id,
        txn_type=record.txn_type,
    )
