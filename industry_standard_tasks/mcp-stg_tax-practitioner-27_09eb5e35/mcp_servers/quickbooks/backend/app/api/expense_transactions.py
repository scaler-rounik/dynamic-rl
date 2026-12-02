"""Expense Transactions API routes — Expenses & Bills > Expense transactions page."""

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import asc, case, cast, desc, func, Integer
from sqlalchemy.orm import Session, joinedload, subqueryload

from app.api.deps import DbSession
from app.models.transaction import Transaction
from app.models.register_transaction import RegisterTransaction
from app.schemas.expense_transactions import (
    ExpenseTransactionItem,
    ExpenseTransactionListResponse,
    TransactionActionResponse,
    UpdateExpenseTransactionRequest,
)
from app.api.transactions import _update_account_balance, _update_cc_payment_balance

router = APIRouter(prefix="/expense-transactions", tags=["expense-transactions"])

DEFAULT_COMPANY_ID = 1

EXPENSE_TXN_TYPES = [
    "Expense",
    "Cash Expense",
    "Credit Card Expense",
    "Credit Card Credit",
    "Credit Card Payment",
    "Check",
    "Bill",
    "Bill Payment",
    "Bill Payment (Check)",
    "Bill Payment (Credit Card)",
    "Purchase Order",
    "Vendor Credit",
]

TYPE_FILTER_MAP: dict[str, list[str]] = {
    "all": EXPENSE_TXN_TYPES,
    "expense": ["Expense"],
    "bill": ["Bill"],
    "bill_payment": ["Bill Payment", "Bill Payment (Check)", "Bill Payment (Credit Card)"],
    "check": ["Check"],
    "purchase_order": ["Purchase Order"],
    "recently_paid": EXPENSE_TXN_TYPES,
    "vendor_credit": ["Vendor Credit"],
    "credit_card_payment": ["Credit Card Payment"],
    "expense_receipt_reminder": ["Expense"],
}


def _parse_date_range(date_filter: str) -> tuple[str | None, str | None]:
    """Return (start, end) date strings for a filter key."""
    today = date.today()

    def fmt(d: date) -> str:
        return d.strftime("%Y-%m-%d")

    if date_filter == "all":
        return None, None
    elif date_filter == "today":
        return fmt(today), fmt(today)
    elif date_filter == "yesterday":
        d = today - timedelta(days=1)
        return fmt(d), fmt(d)
    elif date_filter == "this_week":
        start = today - timedelta(days=today.weekday())
        return fmt(start), fmt(today)
    elif date_filter == "last_week":
        start = today - timedelta(days=today.weekday() + 7)
        end = start + timedelta(days=6)
        return fmt(start), fmt(end)
    elif date_filter == "this_month":
        start = today.replace(day=1)
        return fmt(start), fmt(today)
    elif date_filter == "last_month":
        if today.month == 1:
            start = date(today.year - 1, 12, 1)
            end = date(today.year, 1, 1) - timedelta(days=1)
        else:
            start = date(today.year, today.month - 1, 1)
            end = date(today.year, today.month, 1) - timedelta(days=1)
        return fmt(start), fmt(end)
    elif date_filter == "last_30_days":
        return fmt(today - timedelta(days=29)), fmt(today)
    elif date_filter == "last_3_months":
        return fmt(today - timedelta(days=90)), fmt(today)
    elif date_filter == "last_6_months":
        return fmt(today - timedelta(days=180)), fmt(today)
    elif date_filter == "last_12_months":
        return fmt(today - timedelta(days=365)), fmt(today)
    elif date_filter == "last_year":
        return fmt(date(today.year - 1, 1, 1)), fmt(date(today.year - 1, 12, 31))
    elif date_filter == "year_to_date":
        return fmt(date(today.year, 1, 1)), fmt(today)
    elif date_filter == "this_year":
        return fmt(date(today.year, 1, 1)), fmt(date(today.year, 12, 31))
    elif date_filter.isdigit():
        year = int(date_filter)
        return fmt(date(year, 1, 1)), fmt(date(year, 12, 31))
    else:
        return None, None


def _compute_category(txn: Transaction) -> str | None:
    """Derive display category for the expense-transactions list.

    Priority:
    1. An explicitly stored txn.category (set by PATCH or create) wins.
    2. Otherwise derive from line items: multiple distinct → "--Split--",
       single → that name.
    """
    if txn.category:
        return txn.category
    if txn.lines:
        categories = {line.category for line in txn.lines if line.category}
        if len(categories) > 1:
            return "--Split--"
        if len(categories) == 1:
            return next(iter(categories))
    return None


_CREDIT_TXN_TYPES = {
    "Credit Card Credit",
    "Vendor Credit",
    "Bill Payment",
    "Bill Payment (Check)",
    "Bill Payment (Credit Card)",
    "Cash Expense",
    "Credit Card Payment",
}


def _txn_to_item(txn: Transaction) -> ExpenseTransactionItem:
    vendor_name: str | None = txn.payee_name
    if not vendor_name and txn.vendor:
        vendor_name = txn.vendor.display_name

    raw_total = txn.total or 0.0
    display_total = -abs(raw_total) if txn.txn_type in _CREDIT_TXN_TYPES and raw_total != 0 else raw_total

    return ExpenseTransactionItem(
        id=txn.id,
        txn_date=txn.txn_date or "",
        txn_type=txn.txn_type or "",
        txn_number=txn.txn_number,
        payee_name=vendor_name,
        vendor_id=txn.vendor_id,
        category=_compute_category(txn),
        total=display_total,
        status=txn.status,
        memo=txn.memo,
        delivery_method=txn.delivery_method,
        due_date=txn.due_date,
        balance_due=txn.balance_due or 0.0,
        class_name=txn.class_name,
        location=txn.location,
    )


SORT_COLUMN_MAP: dict[str, str] = {
    "date": "txn_date",
    "type": "txn_type",
    "no": "txn_number",
    "payee": "payee_name",
    "category": "category",
    "status": "status",
    "memo": "memo",
    "class": "class_name",
    "location": "location",
    "due_date": "due_date",
    "balance": "balance_due",
    "total": "total",
}


@router.get("", response_model=ExpenseTransactionListResponse)
def list_expense_transactions(
    txn_type: str = Query(default="all"),
    date_filter: str = Query(default="last_12_months"),
    status: str | None = Query(default=None),
    delivery_method: str | None = Query(default=None),
    payee: str | None = Query(default=None),
    category: str | None = Query(default=None),
    from_date: str | None = Query(default=None),
    to_date: str | None = Query(default=None),
    sort_by: str | None = Query(default=None),
    sort_order: str = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=300),
    db: Session = DbSession,
) -> ExpenseTransactionListResponse:
    """List expense transactions with filters and pagination."""
    allowed_types = TYPE_FILTER_MAP.get(txn_type, EXPENSE_TXN_TYPES)

    query = (
        db.query(Transaction)
        .options(joinedload(Transaction.vendor), subqueryload(Transaction.lines))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(allowed_types),
        )
    )

    # Date range — explicit from_date/to_date override the preset
    if from_date or to_date:
        if from_date:
            query = query.filter(Transaction.txn_date >= from_date)
        if to_date:
            query = query.filter(Transaction.txn_date <= to_date)
    else:
        start_date, end_date = _parse_date_range(date_filter)
        if start_date:
            query = query.filter(Transaction.txn_date >= start_date)
        if end_date:
            query = query.filter(Transaction.txn_date <= end_date)

    # Recently paid: only paid/closed
    if txn_type == "recently_paid":
        thirty_days_ago = (date.today() - timedelta(days=30)).strftime("%Y-%m-%d")
        query = query.filter(
            Transaction.status.in_(["Paid", "Closed"]),
            Transaction.txn_date >= thirty_days_ago,
        )
    elif status and status != "all":
        query = query.filter(Transaction.status.ilike(f"%{status}%"))

    # Delivery method
    if delivery_method and delivery_method != "any":
        query = query.filter(Transaction.delivery_method == delivery_method)

    # Payee search
    if payee:
        query = query.filter(Transaction.payee_name.ilike(f"%{payee}%"))

    # Category filter
    if category:
        query = query.filter(Transaction.category.ilike(f"%{category}%"))

    total = query.count()
    # Sum with sign-flip for credit types so footer matches displayed row totals
    signed_total_expr = case(
        (
            Transaction.txn_type.in_(list(_CREDIT_TXN_TYPES)),
            -func.abs(Transaction.total),
        ),
        else_=Transaction.total,
    )
    total_amount = query.with_entities(func.coalesce(func.sum(signed_total_expr), 0)).scalar()
    total_balance = query.with_entities(func.coalesce(func.sum(Transaction.balance_due), 0)).scalar()

    # Dynamic sorting — nulls/empties always last
    direction = desc if sort_order == "desc" else asc
    if sort_by and sort_by in SORT_COLUMN_MAP:
        if sort_by == "no":
            col = Transaction.txn_number
            nulls_last = case((col.is_(None), 1), (col == "", 1), else_=0)
            # Safe numeric sort: CAST returns 0 for non-numeric in SQLite,
            # so treat as numeric only when cast != 0 or original is literally "0"
            cast_int = cast(col, Integer)
            numeric_val = case(((cast_int != 0) | (col == "0"), cast_int), else_=None)
            query = query.order_by(nulls_last, direction(numeric_val), direction(col), Transaction.id.desc())
        elif sort_by == "total":
            # Sort by signed total so credit types (negative display) sort correctly
            sort_expr = case(
                (Transaction.txn_type.in_(list(_CREDIT_TXN_TYPES)), -func.abs(Transaction.total)),
                else_=Transaction.total,
            )
            query = query.order_by(direction(sort_expr), Transaction.id.desc())
        else:
            col = getattr(Transaction, SORT_COLUMN_MAP[sort_by])
            nulls_last = case((col.is_(None), 1), (col == "", 1), else_=0)
            query = query.order_by(nulls_last, direction(col), Transaction.id.desc())
    else:
        query = query.order_by(Transaction.txn_date.desc(), Transaction.id.desc())

    txns = (
        query.offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    total_pages = max(1, (total + page_size - 1) // page_size)

    return ExpenseTransactionListResponse(
        transactions=[_txn_to_item(t) for t in txns],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        total_amount=total_amount,
        total_balance=total_balance,
    )


@router.patch("/{txn_id}", response_model=ExpenseTransactionItem)
def update_expense_transaction(
    txn_id: int,
    body: UpdateExpenseTransactionRequest,
    db: Session = DbSession,
) -> ExpenseTransactionItem:
    """Update an expense transaction (category, status, delivery method)."""
    txn = (
        db.query(Transaction)
        .options(joinedload(Transaction.vendor), subqueryload(Transaction.lines))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if body.category is not None:
        txn.category = body.category
    if body.status is not None:
        txn.status = body.status
    if body.delivery_method is not None:
        txn.delivery_method = body.delivery_method

    db.commit()
    db.refresh(txn)
    return _txn_to_item(txn)


@router.delete("/{txn_id}", response_model=TransactionActionResponse)
def delete_expense_transaction(
    txn_id: int,
    db: Session = DbSession,
) -> TransactionActionResponse:
    """Delete an expense transaction permanently."""
    txn = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    # Reverse account balance adjustment before deleting
    _update_account_balance(db, txn.account_id, 0, txn.txn_type, reverse_amount=txn.total)
    cc_acct_id = next((l.account_id for l in txn.lines if l.account_id), None)
    _update_cc_payment_balance(db, cc_acct_id, 0, txn.txn_type, reverse_amount=txn.total)
    # Remove related register entries to avoid FK constraint violation
    db.query(RegisterTransaction).filter(RegisterTransaction.transaction_id == txn_id).delete()
    db.delete(txn)
    db.commit()
    return TransactionActionResponse(success=True, id=txn_id)


@router.post("/{txn_id}/void", response_model=TransactionActionResponse)
def void_expense_transaction(
    txn_id: int,
    db: Session = DbSession,
) -> TransactionActionResponse:
    """Void an expense transaction — sets total/balance to 0 and status to Voided."""
    txn = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    # Reverse account balance for the original amount
    _update_account_balance(db, txn.account_id, 0, txn.txn_type, reverse_amount=txn.total)
    cc_acct_id = next((l.account_id for l in txn.lines if l.account_id), None)
    _update_cc_payment_balance(db, cc_acct_id, 0, txn.txn_type, reverse_amount=txn.total)

    # If voiding a Bill Payment, reverse the paid bills back to Open
    original_total = txn.total or 0.0
    if txn.txn_type in ("Bill Payment", "Bill Payment (Check)", "Bill Payment (Credit Card)") and original_total > 0:
        vendor_bills = (
            db.query(Transaction)
            .filter(
                Transaction.company_id == DEFAULT_COMPANY_ID,
                Transaction.txn_type == "Bill",
                Transaction.vendor_id == txn.vendor_id,
                Transaction.status == "Paid",
            )
            .all()
        )
        remaining = original_total
        for bill in vendor_bills:
            if remaining <= 0:
                break
            if abs(bill.total - remaining) < 0.01 or bill.total <= remaining:
                bill.balance_due = bill.total
                bill.status = "Open"
                remaining -= bill.total

    txn.total = 0.0
    txn.subtotal = 0.0
    txn.tax_amount = 0.0
    txn.balance_due = 0.0
    txn.status = "Voided"
    # Zero out line item amounts so Copy reflects the voided state
    for line in txn.lines:
        line.amount = 0.0
        if line.quantity is not None:
            line.quantity = 0.0
        if line.unit_price is not None:
            line.unit_price = 0.0
    db.commit()
    return TransactionActionResponse(success=True, id=txn_id)
