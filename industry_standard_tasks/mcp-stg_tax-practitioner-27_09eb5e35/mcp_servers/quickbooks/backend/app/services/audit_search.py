"""Typeahead behind the Audit Log's search box.

QBO offers two groups — transactions and contacts — and prints each hit as a
pipe-joined line of whatever fields it holds. The parts are returned separately
so the UI can bold the matched run inside each one.
"""

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.report_audit_log import AuditSearchHit, AuditSearchResults

#: How many hits each group returns, matching the length of QBO's list.
LIMIT = 15


def _money(amount: float | None) -> str:
    return f"${amount:,.2f}" if amount is not None else ""


def _matches(parts: list[str], needle: str) -> bool:
    return any(needle in part.lower() for part in parts if part)


def _transaction_hits(
    db: Session, company_id: int, needle: str
) -> list[AuditSearchHit]:
    customers = {
        row[0]: row[1]
        for row in db.query(Customer.id, Customer.display_name)
        .filter(Customer.company_id == company_id)
        .all()
    }
    vendors = {
        row[0]: row[1]
        for row in db.query(Vendor.id, Vendor.display_name)
        .filter(Vendor.company_id == company_id)
        .all()
    }

    hits: list[AuditSearchHit] = []
    for txn in (
        db.query(Transaction)
        .filter(Transaction.company_id == company_id)
        .order_by(Transaction.txn_date.desc())
        .all()
    ):
        name = (
            (customers.get(txn.customer_id) if txn.customer_id else None)
            or (vendors.get(txn.vendor_id) if txn.vendor_id else None)
            or txn.payee_name
            or ""
        )
        number = txn.txn_number or txn.reference_no or ""
        head = f"{txn.txn_type} {number}".strip()
        parts = [
            head,
            name,
            str(txn.customer_id or txn.vendor_id or ""),
            txn.txn_date,
            _money(txn.total),
            txn.memo or "",
        ]
        parts = [part for part in parts if part]
        if not _matches(parts, needle):
            continue
        hits.append(
            AuditSearchHit(
                kind="transaction",
                transaction_id=txn.id,
                txn_type=txn.txn_type,
                name=name or None,
                parts=parts,
            )
        )
        if len(hits) >= LIMIT:
            break
    return hits


def _contact_hits(db: Session, company_id: int, needle: str) -> list[AuditSearchHit]:
    hits: list[AuditSearchHit] = []

    def collect(rows: list, label: str) -> None:
        for row in rows:
            if len(hits) >= LIMIT:
                return
            city = getattr(row, "billing_city", None) or getattr(row, "city", None) or ""
            state = (
                getattr(row, "billing_state", None) or getattr(row, "state", None) or ""
            )
            parts = [
                label,
                row.display_name or "",
                getattr(row, "company_name", None) or "",
                city,
                state,
                getattr(row, "email", None) or "",
            ]
            parts = [part for part in parts if part]
            if _matches(parts, needle):
                hits.append(
                    AuditSearchHit(
                        kind="contact",
                        name=row.display_name,
                        parts=parts,
                    )
                )

    collect(
        db.query(Customer).filter(Customer.company_id == company_id).all(), "Customer"
    )
    collect(db.query(Vendor).filter(Vendor.company_id == company_id).all(), "Vendor")
    return hits


def search(db: Session, company_id: int, query: str) -> AuditSearchResults:
    """Transactions and contacts whose fields contain `query`."""
    needle = query.strip().lower()
    if not needle:
        return AuditSearchResults(transactions=[], contacts=[])
    return AuditSearchResults(
        transactions=_transaction_hits(db, company_id, needle),
        contacts=_contact_hits(db, company_id, needle),
    )
