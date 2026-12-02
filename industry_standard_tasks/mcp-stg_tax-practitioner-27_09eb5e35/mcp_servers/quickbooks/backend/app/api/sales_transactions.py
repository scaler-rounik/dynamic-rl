"""Sales Transactions API routes - Sales & Get Paid > Sales Transactions page."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.clock import now as clock_now
from app.clock import today as clock_today
from app.models.credit_memo import CreditMemo, CreditMemoLine
from app.models.invoice import Invoice, InvoiceLine
from app.models.reconciliation import ReconciliationItem
from app.models.refund_receipt import RefundReceipt, RefundReceiptLine
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction, TransactionLine
from app.schemas.sales_transactions import (
    LinkedInvoiceInfo,
    LinkedPaymentInfo,
    SalesTransactionDetail,
    SalesTransactionItem,
    SalesTransactionListResponse,
    SalesTransactionSummary,
    SendTransactionRequest,
    TransactionLineDetail,
    UpdateTransactionRequest,
)
from app.services.invoice_status import (
    display_status,
    not_due_filter,
    open_filter,
    overdue_filter,
)

router = APIRouter(prefix="/sales/transactions", tags=["sales-transactions"])

DEFAULT_COMPANY_ID = 1

# The Delivery method filter sends codes; the column stores the display text
# (same mapping as the vendor transaction list in app.api.vendors).
_DELIVERY_METHOD_MAP: dict[str, str] = {
    "print_later": "Print later",
    "send_later": "Send later",
    "none": "None",
}

# Transaction types shown in this page
SALES_TXN_TYPES = [
    "Invoice",
    "Sales Receipt",
    "Payment",
    "Estimate",
    "Credit Memo",
    "Refund",
    "Time Charge",
    "Charge",
    "Credit",
    "Delayed Charge",
    "Delayed Credit",
    "Billable Expense Charge",
    "Change Order",
]

TYPE_FILTER_MAP: dict[str, list[str]] = {
    "all": SALES_TXN_TYPES,
    "invoices": ["Invoice"],
    "estimates": ["Estimate"],
    "change_orders": ["Change Order"],
    "credit_memos": ["Credit Memo"],
    "sales_receipts": ["Sales Receipt"],
    "unbilled_income": ["Time Charge", "Charge", "Credit", "Delayed Charge", "Delayed Credit", "Billable Expense Charge"],
    "money_received": ["Payment"],
    "recently_paid": ["Invoice", "Sales Receipt", "Refund"],
}

RECENTLY_PAID_STATUSES: list[str] = ["Paid", "Closed"]


def _parse_date_range(date_filter: str) -> tuple[str | None, str | None]:
    """Return (start_date, end_date) strings for a date filter key."""
    today = clock_today()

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
        return fmt(start), None
    elif date_filter == "last_week":
        start = today - timedelta(days=today.weekday() + 7)
        end = start + timedelta(days=6)
        return fmt(start), fmt(end)
    elif date_filter == "this_month":
        start = today.replace(day=1)
        return fmt(start), None
    elif date_filter == "last_month":
        if today.month == 1:
            start = date(today.year - 1, 12, 1)
            end = date(today.year, 1, 1) - timedelta(days=1)
        else:
            start = date(today.year, today.month - 1, 1)
            end = date(today.year, today.month, 1) - timedelta(days=1)
        return fmt(start), fmt(end)
    elif date_filter == "last_30_days":
        return fmt(today - timedelta(days=29)), None
    elif date_filter == "this_quarter":
        q = (today.month - 1) // 3
        start = date(today.year, q * 3 + 1, 1)
        return fmt(start), None
    elif date_filter == "last_quarter":
        q = (today.month - 1) // 3
        if q == 0:
            start = date(today.year - 1, 10, 1)
            end = date(today.year, 1, 1) - timedelta(days=1)
        else:
            start_m = (q - 1) * 3 + 1
            end_m = q * 3
            start = date(today.year, start_m, 1)
            next_m = end_m + 1
            if next_m > 12:
                end = date(today.year + 1, 1, 1) - timedelta(days=1)
            else:
                end = date(today.year, next_m, 1) - timedelta(days=1)
        return fmt(start), fmt(end)
    elif date_filter == "last_3_months":
        return fmt(today - timedelta(days=90)), None
    elif date_filter == "last_6_months":
        return fmt(today - timedelta(days=180)), None
    elif date_filter == "last_12_months":
        return fmt(today - timedelta(days=365)), None
    elif date_filter == "year_to_date":
        return fmt(date(today.year, 1, 1)), None
    elif date_filter == "this_year":
        return fmt(date(today.year, 1, 1)), fmt(date(today.year, 12, 31))
    elif date_filter == "last_year":
        return fmt(date(today.year - 1, 1, 1)), fmt(date(today.year - 1, 12, 31))
    elif date_filter.isdigit():
        # A specific year like "2025"
        year = int(date_filter)
        return fmt(date(year, 1, 1)), fmt(date(year, 12, 31))
    else:
        return None, None


def _compute_invoice_display_status(txn: Transaction) -> str | None:
    """Human-readable aging status for an invoice, recomputed from due_date.

    Delegates to the shared rule so the table, the money bar and the dashboard
    can't disagree about which invoices are overdue.
    """
    return display_status(txn, clock_today())


def _iso_to_mdy(date_str: str | None) -> str | None:
    """Convert YYYY-MM-DD to MM/DD/YYYY for API responses."""
    if not date_str:
        return None
    parts = date_str.split("-")
    if len(parts) == 3 and len(parts[0]) == 4:
        return f"{parts[1]}/{parts[2]}/{parts[0]}"
    return date_str


_CREDIT_TYPES = {"Credit Memo", "Refund", "Credit", "Delayed Credit"}


def _compute_total_before_tax(txn: Transaction, is_credit: bool = False) -> float:
    """Compute total_before_tax for API response.

    - For payments: negative of total (payments reduce receivables)
    - For credit types (Credit Memo, Refund, Credit, Delayed Credit): negative
    - For others: subtotal or (total - tax)
    """
    if txn.txn_type == "Payment":
        return -(txn.total or 0)
    if is_credit or txn.txn_type in _CREDIT_TYPES:
        base = txn.subtotal if txn.subtotal else (abs(txn.total or 0) - abs(txn.tax_amount or 0))
        return -abs(base)
    return (txn.total or 0) - (txn.tax_amount or 0)


def _txn_to_item(txn: Transaction) -> SalesTransactionItem:
    from datetime import date as date_cls

    customer_name: str | None = None
    customer_email: str | None = None
    if txn.customer:
        customer_name = txn.customer.display_name
        customer_email = txn.customer.email

    # For Payment/Charge/Credit/Time Charge, use txn_date as due_date if not set
    effective_due_date = txn.due_date
    if not effective_due_date and txn.txn_type in ("Payment", "Charge", "Credit", "Time Charge"):
        effective_due_date = txn.txn_date

    aging: int | None = None
    if effective_due_date:
        try:
            due = date_cls.fromisoformat(effective_due_date)
            diff = (clock_today() - due).days
            # Invoices only show aging when overdue (diff > 0)
            # Other types show aging >= 0 (days since transaction)
            if txn.txn_type == "Invoice":
                if diff > 0:
                    aging = diff
            elif diff >= 0:
                aging = diff
        except ValueError:
            pass

    if txn.txn_type == "Invoice":
        display_status = _compute_invoice_display_status(txn)
    elif txn.txn_type == "Credit Memo" and txn.status == "Partially applied":
        # Sales transactions table shows "Unapplied" for partially applied CMs
        display_status = "Unapplied"
    elif txn.txn_type == "Payment" and txn.status == "Paid":
        display_status = "Closed"
    else:
        display_status = txn.status

    is_credit = txn.txn_type in ("Credit Memo", "Refund", "Credit", "Delayed Credit")

    # For Credit Memo/Refund/Delayed Credit: negate amounts to show as credits
    if is_credit:
        raw_total = txn.total or 0
        display_total = -abs(raw_total)
        raw_tax = txn.tax_amount or 0
        display_tax = -abs(raw_tax)
        # Credit Memo shows negative balance (remaining credit); others show 0
        if txn.txn_type == "Credit Memo":
            display_balance = -(txn.balance_due or 0) if txn.balance_due else 0.0
        else:
            display_balance = 0.0  # Refund, Credit, Delayed Credit
    else:
        display_total = txn.total
        display_tax = txn.tax_amount if txn.tax_amount is not None else 0.0
        display_balance = txn.balance_due if txn.txn_type == "Invoice" and txn.balance_due is not None else 0.0

    return SalesTransactionItem(
        id=txn.id,
        txn_date=_iso_to_mdy(txn.txn_date) or txn.txn_date,
        txn_type=txn.txn_type,
        txn_number=txn.txn_number,
        customer_id=txn.customer_id,
        customer_name=customer_name,
        memo=txn.memo,
        total=display_total,
        status=display_status,
        delivery_method=txn.delivery_method,
        due_date=_iso_to_mdy(effective_due_date) or effective_due_date,
        balance=display_balance,
        email=customer_email,
        aging=aging,
        last_delivered=_iso_to_mdy(txn.sent_date) or txn.sent_date,
        total_before_tax=_compute_total_before_tax(txn, is_credit=is_credit),
        tax_amount=display_tax,
    )


@router.get("/summary", response_model=SalesTransactionSummary)
def get_sales_transactions_summary(
    db: Session = DbSession,
) -> SalesTransactionSummary:
    """Return summary stats for the top of the Sales Transactions page."""
    base = (
        db.query(Transaction)
        .options(joinedload(Transaction.customer))
        .filter(Transaction.company_id == DEFAULT_COMPANY_ID)
    )

    # Estimates
    estimates = base.filter(Transaction.txn_type == "Estimate").all()
    estimates_amount = sum(t.total for t in estimates)

    # Unbilled income (Time Charges, Charges, Credits, Billable Expense Charges).
    # Credit types must be negated to match how the list below displays them —
    # summing raw totals counted credits as income and overstated the bar.
    unbilled = base.filter(
        Transaction.txn_type.in_(TYPE_FILTER_MAP["unbilled_income"])
    ).all()
    unbilled_amount = sum(
        -abs(t.total or 0) if t.txn_type in _CREDIT_TYPES else (t.total or 0)
        for t in unbilled
    )

    # Overdue invoices — derived from due_date, not the stored status string
    overdue = base.filter(
        Transaction.txn_type == "Invoice",
        overdue_filter(clock_today()),
    ).all()
    overdue_amount = sum(t.balance_due for t in overdue)

    # Open invoices and credits (unpaid invoices + unapplied credit memos)
    open_invoices = base.filter(
        Transaction.txn_type.in_(["Invoice", "Credit Memo"]),
        open_filter(),
    ).all()
    open_amount = sum(t.balance_due for t in open_invoices)

    # Recently paid (last 30 days)
    thirty_days_ago = (clock_now() - timedelta(days=30)).strftime("%Y-%m-%d")
    recently_paid = base.filter(
        Transaction.txn_type.in_(TYPE_FILTER_MAP["recently_paid"]),
        Transaction.status.in_(RECENTLY_PAID_STATUSES),
        Transaction.txn_date >= thirty_days_ago,
    ).all()
    recently_paid_amount = sum(t.total for t in recently_paid)

    return SalesTransactionSummary(
        estimates_amount=estimates_amount,
        estimates_count=len(estimates),
        unbilled_income_amount=unbilled_amount,
        overdue_invoices_amount=overdue_amount,
        overdue_invoices_count=len(overdue),
        open_invoices_amount=open_amount,
        open_invoices_count=len(open_invoices),
        recently_paid_amount=recently_paid_amount,
        recently_paid_count=len(recently_paid),
    )


class SalesTransactionsQuery(BaseModel):
    """Validated query parameters for the sales transactions list endpoint."""

    txn_type: str = "all"
    date_filter: str = "last_3_months"
    start_date: date | None = None
    end_date: date | None = None
    customer_id: int | None = None
    status: str | None = None
    delivery_method: str | None = None
    page: int = 1
    page_size: int = 20
    sort_field: str = "txn_date"
    sort_dir: str = "desc"


@router.get("", response_model=SalesTransactionListResponse)
def list_sales_transactions(
    q: SalesTransactionsQuery = Depends(),
    db: Session = DbSession,
) -> SalesTransactionListResponse:
    """List sales transactions with filters and pagination."""
    allowed_types = TYPE_FILTER_MAP.get(q.txn_type, SALES_TXN_TYPES)

    query = (
        db.query(Transaction)
        .options(joinedload(Transaction.customer))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(allowed_types),
        )
    )

    # Date range filter
    if q.date_filter == "custom" and (q.start_date or q.end_date):
        if q.start_date:
            query = query.filter(Transaction.txn_date >= q.start_date.isoformat())
        if q.end_date:
            query = query.filter(Transaction.txn_date <= q.end_date.isoformat())
    else:
        parsed_start, parsed_end = _parse_date_range(q.date_filter)
        if parsed_start:
            query = query.filter(Transaction.txn_date >= parsed_start)
        if parsed_end:
            query = query.filter(Transaction.txn_date <= parsed_end)

    # Customer filter
    if q.customer_id is not None:
        query = query.filter(Transaction.customer_id == q.customer_id)

    # Status filter - "recently_paid" type shows paid ones
    if q.txn_type == "recently_paid":
        query = query.filter(Transaction.status.in_(RECENTLY_PAID_STATUSES))
    elif q.status and q.status != "all":
        _today = clock_today()
        _paid_statuses = ["Paid", "Deposited", "Closed"]
        if q.status == "overdue" or q.status == "needs_attention":
            query = query.filter(overdue_filter(_today))
        elif q.status == "not_due":
            query = query.filter(not_due_filter(_today))
        elif q.status == "open":
            query = query.filter(
                Transaction.txn_type == "Invoice",
                ~Transaction.status.in_(_paid_statuses + ["Voided"]),
            )
        elif q.status == "paid":
            query = query.filter(
                Transaction.txn_type.in_(["Payment", "Sales Receipt"]),
            )
        elif q.status == "unpaid":
            query = query.filter(~Transaction.status.in_(_paid_statuses))
        elif q.status == "not_deposited":
            query = query.filter(Transaction.status == "Paid")
        elif q.status == "deposited":
            query = query.filter(Transaction.status.in_(["Deposited", "Closed"]))
        elif q.status == "paid_header":
            query = query.filter(Transaction.status.in_(_paid_statuses))
        else:
            query = query.filter(Transaction.status.ilike(f"%{q.status}%"))

    # Delivery method filter
    if q.delivery_method and q.delivery_method != "any":
        stored = _DELIVERY_METHOD_MAP.get(q.delivery_method, q.delivery_method)
        query = query.filter(Transaction.delivery_method == stored)

    # Dynamic sorting
    SORT_COL_MAP = {
        "txn_date": Transaction.txn_date,
        "type": Transaction.txn_type,
        "no": Transaction.txn_number,
        "customer": Transaction.customer_id,
        "method": Transaction.delivery_method,
        "memo": Transaction.memo,
        "due_date": Transaction.due_date,
        "balance": Transaction.balance_due,
        "amount": Transaction.total,
        "status": Transaction.status,
    }
    sort_column = SORT_COL_MAP.get(q.sort_field, Transaction.txn_date)
    order = sort_column.desc() if q.sort_dir == "desc" else sort_column.asc()

    total = query.count()
    txns = (
        query.order_by(order, Transaction.id.desc())
        .offset((q.page - 1) * q.page_size)
        .limit(q.page_size)
        .all()
    )

    items = [_txn_to_item(t) for t in txns]
    total_amount = sum(item.total for item in items)
    total_pages = max(1, (total + q.page_size - 1) // q.page_size)

    return SalesTransactionListResponse(
        transactions=items,
        total=total,
        page=q.page,
        page_size=q.page_size,
        total_pages=total_pages,
        total_amount=total_amount,
    )


@router.get("/{txn_id}", response_model=SalesTransactionDetail)
def get_sales_transaction_detail(
    txn_id: int,
    db: Session = DbSession,
) -> SalesTransactionDetail:
    """Return full detail for a single sales transaction (used by the drawer)."""
    txn = (
        db.query(Transaction)
        .options(
            joinedload(Transaction.customer),
            joinedload(Transaction.lines).joinedload(TransactionLine.item),
        )
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if txn is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    customer = txn.customer
    lines: list[TransactionLineDetail] = [
        TransactionLineDetail(
            id=line.id,
            item_id=line.item_id,
            item_name=line.item.name if line.item else None,
            description=line.description,
            quantity=line.quantity,
            unit_price=line.unit_price,
            amount=line.amount or 0.0,
            tax=line.tax if line.tax is not None else False,
        )
        for line in (txn.lines or [])
    ]

    # Prefer type-specific line tables which have accurate tax/item data
    def _type_lines() -> list[TransactionLineDetail] | None:
        if txn.txn_type == "Invoice":
            inv = db.query(Invoice).filter(Invoice.transaction_id == txn.id).first()
            if not inv:
                return None
            return [
                TransactionLineDetail(
                    id=il.id, item_id=il.item_id, item_name=il.item_name,
                    description=il.description, quantity=il.quantity,
                    unit_price=il.unit_price, amount=il.amount or 0.0,
                    tax=bool(il.tax) if il.tax is not None else False,
                )
                for il in db.query(InvoiceLine).filter(InvoiceLine.invoice_id == inv.id, InvoiceLine.line_type == "item", InvoiceLine.item_id.isnot(None)).all()
            ] or None
        if txn.txn_type == "Credit Memo":
            cm = db.query(CreditMemo).filter(CreditMemo.transaction_id == txn.id).first()
            if not cm:
                return None
            return [
                TransactionLineDetail(
                    id=cl.id, item_id=cl.item_id, item_name=cl.item_name,
                    description=cl.description, quantity=cl.quantity,
                    unit_price=cl.unit_price, amount=cl.amount or 0.0,
                    tax=bool(cl.tax) if hasattr(cl, "tax") and cl.tax is not None else False,
                )
                for cl in db.query(CreditMemoLine).filter(CreditMemoLine.credit_memo_id == cm.id).all()
            ] or None
        if txn.txn_type == "Sales Receipt":
            from app.models.sales_receipt import SalesReceipt, SalesReceiptLine
            sr = db.query(SalesReceipt).filter(SalesReceipt.transaction_id == txn.id).first()
            if not sr:
                return None
            return [
                TransactionLineDetail(
                    id=sl.id, item_id=sl.item_id, item_name=getattr(sl, "item_name", None),
                    description=sl.description, quantity=sl.quantity,
                    unit_price=sl.unit_price, amount=sl.amount or 0.0,
                    tax=bool(sl.tax) if hasattr(sl, "tax") and sl.tax is not None else False,
                )
                for sl in db.query(SalesReceiptLine).filter(SalesReceiptLine.sales_receipt_id == sr.id).all()
            ] or None
        if txn.txn_type in ("Refund", "Refund Receipt"):
            rr = db.query(RefundReceipt).filter(RefundReceipt.transaction_id == txn.id).first()
            if not rr:
                return None
            return [
                TransactionLineDetail(
                    id=rl.id, item_id=rl.item_id, item_name=getattr(rl, "item_name", None),
                    description=rl.description, quantity=rl.quantity,
                    unit_price=rl.unit_price, amount=rl.amount or 0.0,
                    tax=bool(rl.tax) if hasattr(rl, "tax") and rl.tax is not None else False,
                )
                for rl in db.query(RefundReceiptLine).filter(RefundReceiptLine.refund_receipt_id == rr.id).all()
            ] or None
        return None

    type_specific = _type_lines()
    if type_specific:
        lines = type_specific

    linked_payments: list[LinkedPaymentInfo] = []
    if txn.customer_id and txn.txn_type == "Invoice":
        # Find all payments referencing this invoice via TransactionLine markers
        inv_rec = db.query(Invoice).filter(Invoice.transaction_id == txn.id).first()
        marker_descs = [f"credit_application:{txn.id}"]
        if inv_rec:
            marker_descs.append(f"invoice_payment:{inv_rec.id}")
        alloc_lines = (
            db.query(TransactionLine)
            .filter(TransactionLine.description.in_(marker_descs))
            .all()
        )
        if alloc_lines:
            pay_ids = list({tl.transaction_id for tl in alloc_lines})
            amount_map: dict[int, float] = {}
            for tl in alloc_lines:
                amount_map[tl.transaction_id] = tl.amount or 0.0
            pay_txns = (
                db.query(Transaction)
                .filter(
                    Transaction.id.in_(pay_ids),
                    Transaction.txn_type == "Payment",
                    Transaction.status != "Voided",
                )
                .order_by(Transaction.txn_date.asc())
                .all()
            )
            linked_payments = [
                LinkedPaymentInfo(
                    id=p.id,
                    txn_number=p.txn_number,
                    txn_date=_iso_to_mdy(p.txn_date) or p.txn_date,
                    total=amount_map.get(p.id, p.total),
                    delivery_method=p.delivery_method,
                )
                for p in pay_txns
            ]
    elif txn.customer_id and txn.txn_type == "Credit Memo":
        # Find payments that consumed credit from this credit memo
        # Look for TransactionLines with description "credit_source:{this_txn_id}"
        credit_source_tag = f"credit_source:{txn.id}"
        cm_payment_lines = (
            db.query(TransactionLine)
            .filter(TransactionLine.description == credit_source_tag)
            .all()
        )
        if cm_payment_lines:
            payment_ids = list({tl.transaction_id for tl in cm_payment_lines})
            cm_linked_txns = (
                db.query(Transaction)
                .filter(
                    Transaction.id.in_(payment_ids),
                    Transaction.company_id == DEFAULT_COMPANY_ID,
                    Transaction.status != "Voided",
                )
                .order_by(Transaction.txn_date.asc())
                .all()
            )
            # Build a map of payment_id -> amount from the credit_source lines
            amount_map: dict[int, float] = {}
            for tl in cm_payment_lines:
                amount_map[tl.transaction_id] = tl.amount or 0.0
            linked_payments = [
                LinkedPaymentInfo(
                    id=p.id,
                    txn_number=p.txn_number,
                    txn_date=_iso_to_mdy(p.txn_date) or p.txn_date,
                    total=amount_map.get(p.id, p.total),
                    delivery_method=p.delivery_method,
                )
                for p in cm_linked_txns
            ]
        else:
            # Fallback for older data: find auto-payments by customer + memo
            auto_memo = "Created by QB Online to link credits to charges."
            fallback_txns = (
                db.query(Transaction)
                .filter(
                    Transaction.company_id == DEFAULT_COMPANY_ID,
                    Transaction.txn_type == "Payment",
                    Transaction.customer_id == txn.customer_id,
                    Transaction.memo == auto_memo,
                    Transaction.status != "Voided",
                )
                .order_by(Transaction.txn_date.asc())
                .all()
            )
            for p in fallback_txns:
                ca_lines = (
                    db.query(TransactionLine)
                    .filter(
                        TransactionLine.transaction_id == p.id,
                        TransactionLine.description.like("credit_application:%"),
                    )
                    .all()
                )
                amt = sum(tl.amount or 0.0 for tl in ca_lines) if ca_lines else (p.total or 0.0)
                if amt > 0:
                    linked_payments.append(LinkedPaymentInfo(
                        id=p.id,
                        txn_number=p.txn_number,
                        txn_date=_iso_to_mdy(p.txn_date) or p.txn_date,
                        total=amt,
                        delivery_method=p.delivery_method,
                    ))

    # Look up discount / payment info from linked records
    discount_value: float | None = None
    discount_type: str | None = None
    payment_method_name: str | None = None
    if txn.txn_type == "Credit Memo":
        cm = (
            db.query(CreditMemo)
            .filter(CreditMemo.transaction_id == txn.id)
            .first()
        )
        if cm:
            discount_value = cm.discount_value
            discount_type = cm.discount_type
    elif txn.txn_type == "Refund":
        rr = (
            db.query(RefundReceipt)
            .filter(RefundReceipt.transaction_id == txn.id)
            .first()
        )
        if rr:
            discount_value = rr.discount_value
            discount_type = rr.discount_type
            payment_method_name = rr.payment_method_name

    # For converted Estimates / Delayed Charges / Delayed Credits, look up the linked invoice
    linked_invoice: LinkedInvoiceInfo | None = None
    convertible_types = {"Estimate", "Charge", "Credit", "Delayed Charge", "Delayed Credit"}
    if txn.txn_type in convertible_types and txn.source_txn_id:
        inv_txn = (
            db.query(Transaction)
            .filter(
                Transaction.id == txn.source_txn_id,
                Transaction.txn_type == "Invoice",
            )
            .first()
        )
        if inv_txn:
            linked_invoice = LinkedInvoiceInfo(
                id=inv_txn.id,
                txn_number=inv_txn.txn_number,
            )

    return SalesTransactionDetail(
        id=txn.id,
        txn_type=txn.txn_type or "",
        txn_number=str(txn.txn_number) if txn.txn_number else None,
        txn_date=_iso_to_mdy(txn.txn_date) or txn.txn_date or "",
        due_date=_iso_to_mdy(txn.due_date) or txn.due_date,
        customer_id=txn.customer_id,
        status=txn.status,
        memo=txn.memo,
        total=txn.total or 0.0,
        balance_due=txn.balance_due,
        delivery_method=txn.delivery_method,
        sent_date=_iso_to_mdy(txn.sent_date) or txn.sent_date,
        sent_to=txn.sent_to,
        sent_cc=txn.sent_cc,
        sent_bcc=txn.sent_bcc,
        customer_name=customer.display_name if customer else None,
        customer_first_name=customer.first_name if customer else None,
        customer_company_name=customer.company_name if customer else None,
        customer_email=customer.email if customer else None,
        customer_phone=customer.phone if customer else None,
        customer_mobile=customer.mobile if customer else None,
        customer_fax=customer.fax if customer else None,
        customer_website=customer.website if customer else None,
        customer_billing_address=customer.billing_address if customer else None,
        discount_value=discount_value,
        discount_type=discount_type,
        payment_method_name=payment_method_name,
        lines=lines,
        linked_payments=linked_payments,
        linked_invoice=linked_invoice,
    )


@router.patch("/{txn_id}", response_model=SalesTransactionItem)
def update_sales_transaction(
    txn_id: int,
    body: UpdateTransactionRequest,
    db: Session = DbSession,
) -> SalesTransactionItem:
    """Update a sales transaction (status, delivery method, etc.)."""
    txn = (
        db.query(Transaction)
        .options(joinedload(Transaction.customer))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if body.status is not None:
        txn.status = body.status
    if body.delivery_method is not None:
        txn.delivery_method = body.delivery_method
    if body.fulfillment_status is not None:
        txn.fulfillment_status = body.fulfillment_status

    db.commit()
    db.refresh(txn)
    return _txn_to_item(txn)


@router.post("/{txn_id}/send", response_model=SalesTransactionItem)
def send_sales_transaction(
    txn_id: int,
    body: SendTransactionRequest,
    db: Session = DbSession,
) -> SalesTransactionItem:
    """Send a sales transaction via email and update its delivery status."""
    txn = (
        db.query(Transaction)
        .options(joinedload(Transaction.customer))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    today_str = clock_today().strftime("%Y-%m-%d")
    txn.delivery_method = "Email"
    txn.sent_date = today_str
    txn.sent_to = body.to
    txn.sent_cc = body.cc if body.cc else None
    txn.sent_bcc = body.bcc if body.bcc else None

    # Save email to customer record if requested
    if body.save_email and txn.customer and body.to.strip():
        txn.customer.email = body.to.strip().split(",")[0].strip()

    db.commit()
    db.refresh(txn)
    return _txn_to_item(txn)


@router.post("/{txn_id}/void", response_model=SalesTransactionItem)
def void_sales_transaction(
    txn_id: int,
    db: Session = DbSession,
) -> SalesTransactionItem:
    """Void a sales transaction — sets status to Voided and zeroes amounts."""
    txn = (
        db.query(Transaction)
        .options(joinedload(Transaction.customer))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    txn.status = "Voided"
    txn.subtotal = 0.0
    txn.tax_amount = 0.0
    txn.balance_due = 0.0
    txn.total = 0.0
    txn.memo = "Voided"
    for tl in txn.lines:
        tl.quantity = 0
        tl.unit_price = 0
        tl.amount = 0

    # Also void linked invoice record if it exists
    linked_invoice = db.query(Invoice).filter(Invoice.transaction_id == txn_id).first()
    if linked_invoice:
        # Reverse auto-payments from credit memos that applied to this invoice
        credit_app_lines = (
            db.query(TransactionLine)
            .filter(TransactionLine.description == f"credit_application:{txn_id}")
            .all()
        )
        auto_pay_ids = {tl.transaction_id for tl in credit_app_lines}
        if auto_pay_ids:
            auto_pays = (
                db.query(Transaction)
                .filter(Transaction.id.in_(auto_pay_ids), Transaction.status != "Voided")
                .all()
            )
            for ap in auto_pays:
                # Find the credit_source line to restore the CM balance
                for tl in ap.lines:
                    if tl.description and tl.description.startswith("credit_source:"):
                        cm_txn_id_ref = int(tl.description.split(":")[1])
                        cm_rec = db.query(CreditMemo).filter(CreditMemo.transaction_id == cm_txn_id_ref).first()
                        if cm_rec and cm_rec.status != "Voided":
                            cm_rec.balance_due = round(float(cm_rec.balance_due or 0) + (tl.amount or 0), 2)
                            # Update CM status
                            if float(cm_rec.balance_due) >= float(cm_rec.total):
                                cm_rec.status = "Unapplied"
                            elif float(cm_rec.balance_due) > 0:
                                cm_rec.status = "Partially applied"
                            # Sync CM transaction record
                            cm_txn_rec = db.query(Transaction).filter(Transaction.id == cm_txn_id_ref).first()
                            if cm_txn_rec:
                                cm_txn_rec.balance_due = float(cm_rec.balance_due)
                                cm_txn_rec.status = cm_rec.status
                # Void the auto-payment
                ap.status = "Voided"
                ap.total = 0.0
                ap.balance_due = 0.0
                ap.memo = "Voided"
                for tl in ap.lines:
                    tl.amount = 0

        linked_invoice.status = "Voided"
        linked_invoice.subtotal = 0.0
        linked_invoice.tax_amount = 0.0
        linked_invoice.balance_due = 0.0
        linked_invoice.total = 0.0
        linked_invoice.discount_value = 0.0
        linked_invoice.shipping_amount = 0.0
        linked_invoice.memo_on_statement = "Voided"
        for line in linked_invoice.lines:
            line.quantity = 0
            line.unit_price = 0
            line.amount = 0

    # Also void linked credit memo record if it exists
    linked_cm = db.query(CreditMemo).filter(CreditMemo.transaction_id == txn_id).first()
    if linked_cm:
        # Find auto-payments specifically linked to THIS credit memo via credit_source lines
        cm_txn_id_str = str(txn_id)
        credit_source_lines = (
            db.query(TransactionLine)
            .filter(TransactionLine.description == f"credit_source:{cm_txn_id_str}")
            .all()
        )
        auto_payment_ids = {tl.transaction_id for tl in credit_source_lines}

        if auto_payment_ids:
            auto_payments = (
                db.query(Transaction)
                .filter(
                    Transaction.id.in_(auto_payment_ids),
                    Transaction.status != "Voided",
                )
                .all()
            )
            for ap in auto_payments:
                # Restore invoice balance_due from the credit_application lines
                for tl in ap.lines:
                    if tl.description and tl.description.startswith("credit_application:"):
                        inv_txn_id = int(tl.description.split(":")[1])
                        inv_txn = db.query(Transaction).filter(Transaction.id == inv_txn_id).first()
                        if inv_txn and inv_txn.status != "Voided":
                            inv_txn.balance_due = round((inv_txn.balance_due or 0) + tl.amount, 2)
                            if inv_txn.balance_due > 0 and inv_txn.status == "Paid":
                                inv_txn.status = "Open"
                        linked_inv = db.query(Invoice).filter(Invoice.transaction_id == inv_txn_id).first()
                        if linked_inv and linked_inv.status != "Voided":
                            linked_inv.balance_due = round((linked_inv.balance_due or 0) + tl.amount, 2)
                            if linked_inv.balance_due > 0 and linked_inv.status == "Paid":
                                linked_inv.status = "Open"
                # Void the auto-payment
                ap.status = "Voided"
                ap.total = 0.0
                ap.balance_due = 0.0
                ap.memo = "Voided"
                for tl in ap.lines:
                    tl.amount = 0

        linked_cm.status = "Voided"
        linked_cm.subtotal = 0
        linked_cm.tax_amount = 0
        linked_cm.balance_due = 0
        linked_cm.total = 0
        linked_cm.discount_value = 0
        linked_cm.shipping_amount = 0
        linked_cm.memo_on_statement = "Voided"
        for line in linked_cm.lines:
            line.quantity = 0
            line.unit_price = 0
            line.amount = 0

    # Also void linked sales receipt record if it exists
    from app.models.sales_receipt import SalesReceipt as SalesReceiptModel
    linked_sr = db.query(SalesReceiptModel).filter(SalesReceiptModel.transaction_id == txn_id).first()
    if linked_sr:
        linked_sr.status = "Voided"
        linked_sr.subtotal = 0
        linked_sr.tax_amount = 0
        linked_sr.total = 0
        linked_sr.amount_received = 0
        linked_sr.balance_due = 0
        linked_sr.discount_value = 0
        linked_sr.message_on_statement = "Voided"
        for line in linked_sr.lines:
            line.quantity = 0
            line.unit_price = 0
            line.amount = 0

    # Also void linked refund receipt record if it exists
    linked_rr = db.query(RefundReceipt).filter(RefundReceipt.transaction_id == txn_id).first()
    if linked_rr:
        linked_rr.status = "Voided"
        linked_rr.subtotal = 0
        linked_rr.tax_amount = 0
        linked_rr.balance_due = 0
        linked_rr.total = 0
        linked_rr.discount_value = 0
        linked_rr.memo_on_statement = "Voided"
        for line in linked_rr.lines:
            line.quantity = 0
            line.unit_price = 0
            line.amount = 0

    db.commit()
    db.refresh(txn)
    return _txn_to_item(txn)


def _cleanup_register(db: Session, txn_id: int) -> None:
    """Delete register transactions + reconciliation items for a transaction.

    A posting transaction holds a row per side of the entry, so every one of
    them has to go or the survivor keeps a foreign key to a deleted transaction.
    """
    for reg in db.query(RegisterTransaction).filter(
        RegisterTransaction.transaction_id == txn_id
    ):
        db.query(ReconciliationItem).filter(
            ReconciliationItem.register_transaction_id == reg.id
        ).delete()
        db.delete(reg)


def _reverse_credit_payments_for_invoice(db: Session, invoice_txn_id: int) -> None:
    """Reverse auto-payments from credit memos that applied to an invoice being deleted."""
    credit_app_lines = (
        db.query(TransactionLine)
        .filter(TransactionLine.description == f"credit_application:{invoice_txn_id}")
        .all()
    )
    auto_pay_ids = {tl.transaction_id for tl in credit_app_lines}
    if not auto_pay_ids:
        return
    auto_pays = (
        db.query(Transaction)
        .filter(Transaction.id.in_(auto_pay_ids), Transaction.status != "Voided")
        .all()
    )
    for ap in auto_pays:
        for tl in ap.lines:
            if tl.description and tl.description.startswith("credit_source:"):
                cm_txn_id_ref = int(tl.description.split(":")[1])
                cm_rec = db.query(CreditMemo).filter(CreditMemo.transaction_id == cm_txn_id_ref).first()
                if cm_rec and cm_rec.status != "Voided":
                    cm_rec.balance_due = round(float(cm_rec.balance_due or 0) + (tl.amount or 0), 2)
                    if float(cm_rec.balance_due) >= float(cm_rec.total):
                        cm_rec.status = "Unapplied"
                    elif float(cm_rec.balance_due) > 0:
                        cm_rec.status = "Partially applied"
                    cm_txn_rec = db.query(Transaction).filter(Transaction.id == cm_txn_id_ref).first()
                    if cm_txn_rec:
                        cm_txn_rec.balance_due = float(cm_rec.balance_due)
                        cm_txn_rec.status = cm_rec.status
        _cleanup_register(db, ap.id)
        db.query(TransactionLine).filter(TransactionLine.transaction_id == ap.id).delete()
        db.delete(ap)


def _reverse_credit_payments_for_cm(db: Session, cm_txn_id: int) -> None:
    """Reverse auto-payments to invoices when a credit memo is being deleted."""
    credit_source_lines = (
        db.query(TransactionLine)
        .filter(TransactionLine.description == f"credit_source:{cm_txn_id}")
        .all()
    )
    auto_pay_ids = {tl.transaction_id for tl in credit_source_lines}
    if not auto_pay_ids:
        return
    auto_pays = (
        db.query(Transaction)
        .filter(Transaction.id.in_(auto_pay_ids), Transaction.status != "Voided")
        .all()
    )
    for ap in auto_pays:
        for tl in ap.lines:
            if tl.description and tl.description.startswith("credit_application:"):
                inv_txn_id = int(tl.description.split(":")[1])
                inv_txn = db.query(Transaction).filter(Transaction.id == inv_txn_id).first()
                if inv_txn and inv_txn.status != "Voided":
                    inv_txn.balance_due = round((inv_txn.balance_due or 0) + (tl.amount or 0), 2)
                    if inv_txn.balance_due > 0 and inv_txn.status == "Paid":
                        inv_txn.status = "Open"
                linked_inv = db.query(Invoice).filter(Invoice.transaction_id == inv_txn_id).first()
                if linked_inv and linked_inv.status != "Voided":
                    linked_inv.balance_due = round((linked_inv.balance_due or 0) + (tl.amount or 0), 2)
                    if linked_inv.balance_due > 0 and linked_inv.status == "Paid":
                        linked_inv.status = "Open"
        _cleanup_register(db, ap.id)
        db.query(TransactionLine).filter(TransactionLine.transaction_id == ap.id).delete()
        db.delete(ap)


@router.delete("/{txn_id}")
def delete_sales_transaction(
    txn_id: int,
    db: Session = DbSession,
) -> dict[str, object]:
    """Delete a sales transaction."""
    txn = (
        db.query(Transaction)
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    # Also delete linked invoice record if it exists
    linked_invoice = db.query(Invoice).filter(Invoice.transaction_id == txn_id).first()
    if linked_invoice:
        # Reverse auto-payments from credit memos before deleting
        _reverse_credit_payments_for_invoice(db, txn_id)
        db.query(InvoiceLine).filter(InvoiceLine.invoice_id == linked_invoice.id).delete()
        db.delete(linked_invoice)

    # Also delete linked credit memo record if it exists
    linked_cm = db.query(CreditMemo).filter(CreditMemo.transaction_id == txn_id).first()
    if linked_cm:
        # Reverse auto-payments to invoices before deleting
        _reverse_credit_payments_for_cm(db, txn_id)
        db.query(CreditMemoLine).filter(CreditMemoLine.credit_memo_id == linked_cm.id).delete()
        db.delete(linked_cm)

    # Also delete linked refund receipt record if it exists
    linked_rr = db.query(RefundReceipt).filter(RefundReceipt.transaction_id == txn_id).first()
    if linked_rr:
        db.query(RefundReceiptLine).filter(RefundReceiptLine.refund_receipt_id == linked_rr.id).delete()
        db.delete(linked_rr)

    # Also delete linked sales receipt record if it exists
    from app.models.sales_receipt import SalesReceipt, SalesReceiptLine
    linked_sr = db.query(SalesReceipt).filter(SalesReceipt.transaction_id == txn_id).first()
    if linked_sr:
        db.query(SalesReceiptLine).filter(SalesReceiptLine.sales_receipt_id == linked_sr.id).delete()
        db.delete(linked_sr)

    # Delete linked register transactions (and their reconciliation items) to
    # avoid FK constraints — an entry has a row per side.
    _cleanup_register(db, txn_id)

    db.delete(txn)
    db.commit()
    return {"success": True, "id": txn_id}
