"""
Composite row builders shared by several activity reports.

Split out of `activity_reports` purely to keep both modules inside the
project's 800-line ceiling; the primitives they build on all live there.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.transaction import Transaction, TransactionLine
from app.schemas.report_activity import ActivityRow
from app.services.activity_reports import (
    DEFAULT_COMPANY_ID,
    PURCHASE_TYPES,
    SALES_TYPES,
    AccountIndex,
    Window,
    customer_names,
    document_register_map,
    item_names,
    posting_flag,
    purchase_line_map,
    register_type_map,
    sale_line_map,
    transactions_in,
    txn_account,
    txn_party,
    vendor_names,
)


def _round(value: float) -> float:
    return round(value, 2)


def line_split_map(db: Session, company_id: int) -> dict[int, str]:
    """
    Transaction id -> the account its item lines distribute to.

    `transaction_lines.account_id` is NULL throughout, so the distribution is
    read from the sibling `category` column. A transaction whose lines name
    more than one account reports "-Split-", as QBO does.
    """
    categories: dict[int, set[str]] = {}
    rows = (
        db.query(TransactionLine)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(Transaction.company_id == company_id)
        .all()
    )
    for line in rows:
        if line.category:
            categories.setdefault(line.transaction_id, set()).add(line.category)
    return {
        txn_id: names.pop() if len(names) == 1 else "-Split-"
        for txn_id, names in categories.items()
    }


class PartyIndex:
    """Names that let a bare payee string be told apart as customer or vendor."""

    def __init__(self, db: Session, company_id: int) -> None:
        self.customers = customer_names(db, company_id)
        self.vendors = vendor_names(db, company_id)
        self._customer_by_name = {n.lower(): n for n in self.customers.values() if n}
        self._vendor_by_name = {n.lower(): n for n in self.vendors.values() if n}

    def split(
        self, txn: Transaction | None, payee: str | None
    ) -> tuple[str | None, str | None]:
        """(customer, vendor) for a transaction, falling back to the payee name."""
        if txn is not None:
            if txn.customer_id and txn.customer_id in self.customers:
                return self.customers[txn.customer_id], None
            if txn.vendor_id and txn.vendor_id in self.vendors:
                return None, self.vendors[txn.vendor_id]
        if not payee:
            return None, None
        key = payee.lower()
        return self._customer_by_name.get(key), self._vendor_by_name.get(key)


def latest_txn_date(db: Session) -> str:
    """Newest transaction on record — the anchor for "recent" windows."""
    newest = (
        db.query(Transaction.txn_date)
        .filter(Transaction.company_id == DEFAULT_COMPANY_ID)
        .order_by(Transaction.txn_date.desc())
        .first()
    )
    return newest[0] if newest else datetime.today().strftime("%Y-%m-%d")


def sales_line_rows(db: Session, window: Window) -> list[ActivityRow]:
    """Posted sales lines in the window, tagged with customer and transaction."""
    customers = customer_names(db, DEFAULT_COMPANY_ID)
    lines = sale_line_map(db, DEFAULT_COMPANY_ID)
    rows: list[ActivityRow] = []
    for txn in transactions_in(
        db, DEFAULT_COMPANY_ID, window.start, window.end, SALES_TYPES
    ):
        name = customers.get(txn.customer_id) if txn.customer_id else txn.payee_name
        for line in lines.get(txn.id, []):
            rows.append(
                line.model_copy(
                    update={
                        "txn_id": txn.id,
                        "txn_date": txn.txn_date,
                        "txn_type": txn.txn_type,
                        "txn_number": txn.txn_number,
                        "name": name,
                    }
                )
            )
    return rows


def purchase_line_rows(db: Session, window: Window) -> list[ActivityRow]:
    """
    Purchase lines in the window, tagged with vendor and transaction.

    Purchases with no stored lines still contribute a single row carrying the
    transaction's own total and category.
    """
    vendors = vendor_names(db, DEFAULT_COMPANY_ID)
    items = item_names(db, DEFAULT_COMPANY_ID)
    lines = purchase_line_map(db, DEFAULT_COMPANY_ID, items)
    reg_types = register_type_map(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = []
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, window.start, window.end):
        kind = reg_types.get(txn.id, txn.txn_type)
        if kind not in PURCHASE_TYPES:
            continue
        name = vendors.get(txn.vendor_id) if txn.vendor_id else txn.payee_name
        if not name:
            continue
        fallback = ActivityRow(
            id=f"ptxn-{txn.id}",
            amount=_round(txn.total or 0.0),
            memo=txn.memo,
            account=txn.category,
        )
        for line in lines.get(txn.id) or [fallback]:
            rows.append(
                line.model_copy(
                    update={
                        "id": f"{name}-{line.id}",
                        "txn_id": txn.id,
                        "txn_date": txn.txn_date,
                        "txn_type": kind,
                        "txn_number": txn.txn_number,
                        "name": name,
                    }
                )
            )
    return rows


def applied_payment_rows(
    db: Session,
    window: Window,
    source_types: frozenset[str],
    payment_types: frozenset[str],
    party: dict[int, str],
    party_field: str,
) -> list[ActivityRow]:
    """
    Source documents in the window, each followed by the payments applied to it.

    Payments point at what they settle through `transactions.source_txn_id`,
    and are shown negative so a group's total is what remains outstanding.
    """
    sources = transactions_in(
        db, DEFAULT_COMPANY_ID, window.start, window.end, source_types
    )
    source_ids = {t.id for t in sources}
    payments_by_source: dict[int, list[Transaction]] = {}
    for payment in transactions_in(db, DEFAULT_COMPANY_ID, None, None, payment_types):
        if payment.source_txn_id in source_ids:
            payments_by_source.setdefault(payment.source_txn_id, []).append(payment)

    rows: list[ActivityRow] = []
    for txn in sources:
        key = getattr(txn, party_field)
        name = party.get(key) if key else txn.payee_name
        if not name:
            continue
        rows.append(
            ActivityRow(
                id=f"src-{txn.id}",
                txn_id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                due_date=txn.due_date,
                name=name,
                memo=txn.memo,
                amount=_round(txn.total or 0.0),
                open_balance=_round(txn.balance_due or 0.0),
            )
        )
        for payment in payments_by_source.get(txn.id, []):
            rows.append(
                ActivityRow(
                    id=f"pmt-{payment.id}",
                    txn_id=payment.id,
                    txn_date=payment.txn_date,
                    txn_type=payment.txn_type,
                    txn_number=payment.txn_number,
                    name=name,
                    memo=payment.memo,
                    amount=_round(-(payment.total or 0.0)),
                )
            )
    return rows


def dated_transaction_rows(db: Session, window: Window) -> list[ActivityRow]:
    """
    One row per transaction, preferring the register's view of it.

    Register-backed transactions are stored with a generic "Journal" type, so
    where a register row exists it supplies the real type, reference, payee
    and the pair of accounts the entry moves between. The register the row
    lives on is the transaction's own account; the account it names in
    `account_name` is the other side, which is what QBO's Split column shows.
    """
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    customers = customer_names(db, DEFAULT_COMPANY_ID)
    vendors = vendor_names(db, DEFAULT_COMPANY_ID)
    by_txn = document_register_map(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = []
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, window.start, window.end):
        reg = by_txn.get(txn.id)
        register_account = index.name_of(reg.account_id) if reg else None
        contra = reg.account_name if reg else None
        rows.append(
            ActivityRow(
                id=f"tx-{txn.id}",
                txn_id=txn.id,
                txn_date=txn.txn_date,
                txn_type=reg.txn_type if reg else txn.txn_type,
                txn_number=(reg.ref_no if reg else None) or txn.txn_number,
                name=(reg.payee if reg else None) or txn_party(txn, customers, vendors),
                memo=(reg.memo if reg else None) or txn.memo,
                account=register_account or txn_account(txn, index),
                split=contra if contra != register_account else None,
                posting=posting_flag(txn.txn_type),
                amount=_round(txn.total or 0.0),
            )
        )
    rows.sort(key=lambda r: (r.txn_date or "", r.id))
    return rows
