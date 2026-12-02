"""When a register row's amount is recognised, per accounting method."""

from sqlalchemy.orm import Session

from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction

#: A (recognition date, fraction of the row's amount) pair.
RecognitionEvent = tuple[str, float]

#: Transaction types that settle a receivable or a payable. Only these carry a
#: ``source_txn_id`` pointing at the document they pay off.
PAYMENT_TXN_TYPES: tuple[str, ...] = (
    "Payment",
    "Bill Payment",
    "Bill Payment (Check)",
    "Bill Payment (Credit Card)",
)

#: Document types posting to A/R or A/P: income/expense accrues on the document
#: date but is only *realised* when a payment lands.
DEFERRED_TXN_TYPES: tuple[str, ...] = ("Invoice", "Bill")

#: Money comparisons are floats, so treat sub-cent residue as zero.
EPSILON = 0.005


class RecognitionSchedule:
    """
    Decides the date(s) on which a register row is recognised.

    Accrual recognises everything on the row's own date. Cash recognises a
    document's income/expense on the date(s) its payments land, in proportion to
    the amount each payment settles; the unsettled remainder of a document is
    never recognised. Rows that never went through receivables/payables — cash
    sales, cheques, expenses, credit card charges — keep their own date because
    the money moved then.
    """

    def __init__(self, db: Session, company_id: int, cash_basis: bool) -> None:
        self.cash_basis = cash_basis
        #: document id -> [(payment date, amount applied)], date-ordered
        self._payments: dict[int, list[tuple[str, float]]] = {}
        #: document id -> (total, balance_due)
        self._documents: dict[int, tuple[float, float]] = {}
        #: ids of documents whose recognition waits on a payment
        self._deferred: set[int] = set()

        if cash_basis:
            self._load(db, company_id)

    def _load(self, db: Session, company_id: int) -> None:
        rows = (
            db.query(
                Transaction.id,
                Transaction.txn_type,
                Transaction.txn_date,
                Transaction.total,
                Transaction.balance_due,
                Transaction.source_txn_id,
            )
            .filter(Transaction.company_id == company_id)
            .all()
        )
        for txn_id, txn_type, txn_date, total, balance_due, source_txn_id in rows:
            amount = abs(total or 0.0)
            self._documents[txn_id] = (amount, balance_due or 0.0)
            if txn_type in DEFERRED_TXN_TYPES:
                self._deferred.add(txn_id)
            if source_txn_id is not None and txn_type in PAYMENT_TXN_TYPES:
                self._payments.setdefault(source_txn_id, []).append((txn_date, amount))

        # Several reference A/R invoices are stored as `Journal` transactions and
        # are only identifiable as invoices by the register row backing them.
        ledger_docs = (
            db.query(RegisterTransaction.transaction_id)
            .filter(
                RegisterTransaction.company_id == company_id,
                RegisterTransaction.transaction_id.isnot(None),
                RegisterTransaction.txn_type.in_(DEFERRED_TXN_TYPES),
            )
            .distinct()
            .all()
        )
        self._deferred.update(row[0] for row in ledger_docs if row[0] is not None)

        for events in self._payments.values():
            events.sort()

    @staticmethod
    def _settled_events(
        payments: list[tuple[str, float]], total: float
    ) -> list[RecognitionEvent]:
        """
        Fraction of `total` settled by each payment, oldest payment first.

        The running cap is what keeps a document split across several payments
        from being recognised beyond 100% of its amount — duplicate or
        over-stated payments simply find no capacity left.
        """
        remaining = 1.0
        events: list[RecognitionEvent] = []
        for payment_date, applied in payments:
            if remaining <= 0.0:
                break
            fraction = min(applied / total, remaining)
            if fraction <= 0.0:
                continue
            events.append((payment_date, fraction))
            remaining -= fraction
        return events

    def events(self, txn_date: str, transaction_id: int | None) -> list[RecognitionEvent]:
        """Dates and fractions at which a row belonging to `transaction_id` counts."""
        if not self.cash_basis or transaction_id is None:
            return [(txn_date, 1.0)]

        # Never went through A/R or A/P: the cash moved on the row's own date.
        if transaction_id not in self._deferred:
            return [(txn_date, 1.0)]

        total, balance_due = self._documents.get(transaction_id, (0.0, 0.0))
        payments = self._payments.get(transaction_id)
        if payments and total > EPSILON:
            return self._settled_events(payments, total)

        # Still owed and nothing traceable landed against it: not realised yet.
        if balance_due > EPSILON:
            return []

        # Settled, but by a payment that could not be traced back to it — the
        # document's own date is the best estimate available.
        return [(txn_date, 1.0)]

    @property
    def needs_full_scan(self) -> bool:
        """
        True when rows outside the window may still be recognised inside it.

        Under cash basis a document dated before the window can be paid within
        it, so rows cannot be pre-filtered by their own date.
        """
        return self.cash_basis
