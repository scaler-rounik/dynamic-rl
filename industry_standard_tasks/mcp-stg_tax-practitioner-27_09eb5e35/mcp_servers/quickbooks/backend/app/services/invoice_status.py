"""Single source of truth for invoice aging / overdue classification.

Both the invoices list and the money-bar / dashboard aggregates must agree on
what "overdue" means. Deriving it from ``due_date`` rather than the stored
``status`` string is what keeps them consistent: the stored string is captured
at write time and goes stale as soon as the due date passes.
"""

from __future__ import annotations

from datetime import date as date_cls

from sqlalchemy import ColumnElement, and_, case, func, or_

from app.models.invoice import Invoice
from app.models.transaction import Transaction

# Statuses that settle an invoice — aging no longer applies
TERMINAL_STATUSES = ["Paid", "Deposited", "Closed", "Voided"]

# Settled for the "open" counts: a settled invoice, or a credit memo that has
# been fully applied (it keeps its balance only while "Unapplied"/"Partially
# applied").
SETTLED_STATUSES = [*TERMINAL_STATUSES, "Applied"]


def open_filter() -> ColumnElement[bool]:
    """Invoices / credit memos still open: not paid, deposited, closed, voided or
    fully applied. The one definition behind every "open" count, so Home, the
    Sales money bar and the lists agree."""
    return Transaction.status.notin_(SETTLED_STATUSES)


def _parse(due_date: str | None) -> date_cls | None:
    if not due_date:
        return None
    try:
        return date_cls.fromisoformat(due_date)
    except ValueError:
        return None


def is_overdue(txn: Transaction, today: date_cls) -> bool:
    """True when an unsettled invoice's due date has passed."""
    if (txn.status or "").strip() in TERMINAL_STATUSES:
        return False
    due = _parse(txn.due_date)
    return due is not None and due < today


def overdue_filter(today: date_cls) -> ColumnElement[bool]:
    """SQL equivalent of :func:`is_overdue`, for filtering/paginating in the DB."""
    return and_(
        Transaction.status.notin_(TERMINAL_STATUSES),
        Transaction.due_date.isnot(None),
        Transaction.due_date != "",
        Transaction.due_date < today.isoformat(),
    )


def not_due_filter(today: date_cls) -> ColumnElement[bool]:
    """Unsettled invoices that are not yet overdue (no due date counts as not due)."""
    return and_(
        Transaction.status.notin_(TERMINAL_STATUSES),
        or_(
            Transaction.due_date.is_(None),
            Transaction.due_date == "",
            Transaction.due_date >= today.isoformat(),
        ),
    )


def display_status(txn: Transaction, today: date_cls) -> str | None:
    """Human-readable aging label for an invoice row.

    Recomputed on every read so a row saved as "Due tomorrow" months ago
    doesn't keep claiming it.
    """
    raw = (txn.status or "").strip()
    if raw in TERMINAL_STATUSES or raw.lower() == "partially paid":
        return raw

    due = _parse(txn.due_date)
    if txn.txn_type != "Invoice" or due is None:
        return raw or "Opened"

    diff = (due - today).days
    partially_paid = (
        txn.balance_due is not None
        and txn.total is not None
        and 0 < txn.balance_due < txn.total
    )

    if diff < 0:
        days = abs(diff)
        label = f"Overdue {days} day{'s' if days != 1 else ''}"
        if partially_paid:
            label += f", Partially paid, ${txn.balance_due:.2f} due"
        return label

    if diff == 0:
        label = "Due today"
    elif diff == 1:
        label = "Due tomorrow"
    else:
        label = f"Due in {diff} days"
    if partially_paid:
        label += f", Partially paid, ${txn.balance_due:.2f} due"
    return label


def _invoice_due_iso() -> ColumnElement[str]:
    """``invoices.due_date`` as ISO text.

    Opening-balance invoices (``POST /api/customers``) store ``MM/DD/YYYY``; every
    other writer stores ``YYYY-MM-DD``. Normalising lets one string comparison
    age both.
    """
    col = Invoice.due_date
    return case(
        (
            col.like("__/__/____"),
            func.substr(col, 7, 4) + "-" + func.substr(col, 1, 2) + "-" + func.substr(col, 4, 2),
        ),
        else_=col,
    )


def invoice_overdue_filter(today: date_cls) -> ColumnElement[bool]:
    """:func:`overdue_filter` for the ``invoices`` table.

    Classifies by settled-or-not plus due date rather than by the stored status
    string, which writers spell differently ("Open", "Opened", "Partial",
    "Overdue", "Sent", "Draft", ...).
    """
    return and_(
        Invoice.status.notin_(TERMINAL_STATUSES),
        Invoice.due_date.isnot(None),
        Invoice.due_date != "",
        _invoice_due_iso() < today.isoformat(),
    )


def invoice_not_due_filter(today: date_cls) -> ColumnElement[bool]:
    """:func:`not_due_filter` for the ``invoices`` table."""
    return and_(
        Invoice.status.notin_(TERMINAL_STATUSES),
        or_(
            Invoice.due_date.is_(None),
            Invoice.due_date == "",
            _invoice_due_iso() >= today.isoformat(),
        ),
    )
