"""Vendor API routes."""

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func as sa_func
from sqlalchemy.orm import Session

from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.api.deps import DbSession
from app.models.company import Company
from app.models.item import Item
from app.models.transaction import Transaction, TransactionLine
from app.models.vendor import Vendor
from app.schemas.vendor import (
    VendorCreate,
    VendorList,
    VendorResponse,
    VendorUpdate,
)

router = APIRouter(prefix="/vendors", tags=["vendors"])


class LastTransactionLineItem(BaseModel):
    """A single line item from the last transaction."""

    category: str | None = None
    description: str | None = None
    amount: float = 0.0
    billable: bool = False
    tax: bool = False
    customer_name: str | None = None
    item_id: int | None = None
    item_name: str | None = None
    quantity: float | None = None
    unit_price: float | None = None


class LastTransactionResponse(BaseModel):
    """Last transaction data for auto-recall."""

    category: str | None = None
    total: float = 0.0
    memo: str | None = None
    lines: list[LastTransactionLineItem] = []

DEFAULT_COMPANY_ID = 1

# Transaction types that REDUCE what is owed to a vendor. In the vendor's A/P ledger a
# bill increases the payable and a payment settles it, so these must carry a negative
# sign — otherwise a $75 bill and the $75 payment that clears it both add +75 and the
# column total becomes a meaningless gross sum.
# NOTE: deliberately NOT reusing register_sync.PAYMENT_TXN_TYPES — despite the name that
# set means "money leaves the bank" and includes Bill/Expense/Check, which must stay
# positive here.
# Types whose unpaid balance_due counts toward what the vendor is still owed.
AP_OPEN_BALANCE_TXN_TYPES = frozenset({"Bill", "Item Receipt"})

AP_CREDIT_TXN_TYPES = frozenset(
    {
        "Bill Payment",
        "Bill Payment (Check)",
        "Bill Payment (Credit Card)",
        "Vendor Credit",
        "Credit Card Credit",
        "CC-Credit",
    }
)


def _signed_vendor_amount(txn_type: str | None, total: float) -> float:
    """Return *total* signed for a vendor A/P ledger (payments/credits negative)."""
    amount = float(total or 0.0)
    if txn_type in AP_CREDIT_TXN_TYPES:
        return -abs(amount)
    return amount


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _compute_open_balances(
    db: Session, vendor_name_to_id: dict[str, int] | None = None,
) -> dict[int, float]:
    """Compute open balance per vendor from A/P transactions.

    Open Balance = sum of balance_due on unpaid Bills and Item Receipts. Item Receipts
    post to A/P just as bills do, so excluding them reported a $0 balance for vendors
    that still had an outstanding receipt.
    Matches by vendor_id first, then falls back to payee_name.
    """
    bills = (
        db.query(
            Transaction.vendor_id,
            Transaction.payee_name,
            Transaction.balance_due,
        )
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(AP_OPEN_BALANCE_TXN_TYPES),
        )
        .all()
    )
    result: dict[int, float] = {}
    name_map = vendor_name_to_id or {}
    for vendor_id, payee_name, balance_due in bills:
        resolved_id = vendor_id or name_map.get(payee_name or "")
        if resolved_id is not None:
            result[resolved_id] = result.get(resolved_id, 0.0) + float(
                balance_due or 0.0
            )
    return result


class VendorSummaryResponse(BaseModel):
    """Aggregated vendor summary for dashboard cards."""

    unbilled_total: float = 0.0
    unbilled_count: int = 0
    overdue_total: float = 0.0
    overdue_count: int = 0
    open_total: float = 0.0
    open_count: int = 0
    paid_total: float = 0.0
    paid_count: int = 0


def _is_unbilled_po(txn: Transaction, year_ago_str: str) -> bool:
    """A purchase order from the last 365 days that is still open (not closed/billed).

    Same rule as the per-vendor PO stats in ``list_vendors`` so the Unbilled card,
    its vendor filter and the listed PO counts all agree.
    """
    return bool(txn.txn_date) and txn.txn_date >= year_ago_str and txn.status != "Closed"


@router.get("/summary", response_model=VendorSummaryResponse)
def get_vendor_summary(db: Session = DbSession) -> VendorSummaryResponse:
    """Get aggregated vendor summary stats."""
    today = date.today()
    year_ago = today - timedelta(days=365)
    month_ago = today - timedelta(days=30)
    year_ago_str = year_ago.isoformat()
    month_ago_str = month_ago.isoformat()

    # Only include transactions from active vendors
    active_vendor_ids = {
        v.id
        for v in db.query(Vendor.id).filter(
            Vendor.company_id == DEFAULT_COMPANY_ID, Vendor.is_active == True  # noqa: E712
        ).all()
    }

    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(
                ["Bill", "Bill Payment", "Purchase Order", "Vendor Credit"]
            ),
        )
        .all()
    )
    txns = [t for t in txns if t.vendor_id in active_vendor_ids]

    unbilled_total = 0.0
    unbilled_count = 0
    overdue_total = 0.0
    overdue_count = 0
    open_total = 0.0
    open_count = 0
    paid_total = 0.0
    paid_count = 0

    for t in txns:
        if t.txn_type == "Purchase Order":
            if _is_unbilled_po(t, year_ago_str):
                unbilled_total += abs(t.total)
                unbilled_count += 1
        elif t.txn_type == "Bill":
            if t.balance_due > 0 and t.txn_date >= year_ago_str:
                open_total += t.balance_due
                open_count += 1
                if t.due_date:
                    try:
                        due = date.fromisoformat(t.due_date)
                        if due < today:
                            overdue_total += t.balance_due
                            overdue_count += 1
                    except ValueError:
                        pass
        elif t.txn_type == "Bill Payment" and t.txn_date >= month_ago_str:
            paid_total += abs(t.total)
            paid_count += 1

    return VendorSummaryResponse(
        unbilled_total=unbilled_total,
        unbilled_count=unbilled_count,
        overdue_total=overdue_total,
        overdue_count=overdue_count,
        open_total=open_total,
        open_count=open_count,
        paid_total=paid_total,
        paid_count=paid_count,
    )


def _get_card_filter_vendor_ids(db: Session, card_filter: str) -> set[int]:
    """Return vendor IDs matching a summary card filter."""
    today = date.today()
    year_ago_str = (today - timedelta(days=365)).isoformat()
    month_ago_str = (today - timedelta(days=30)).isoformat()

    # Only consider active vendors
    active_vendor_ids = {
        v.id
        for v in db.query(Vendor.id).filter(
            Vendor.company_id == DEFAULT_COMPANY_ID, Vendor.is_active == True  # noqa: E712
        ).all()
    }

    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(["Bill", "Bill Payment", "Purchase Order", "Vendor Credit"]),
        )
        .all()
    )

    vendor_ids: set[int] = set()
    for t in txns:
        vid = t.vendor_id
        if not vid or vid not in active_vendor_ids:
            continue
        if card_filter == "unbilled":
            if t.txn_type == "Purchase Order" and _is_unbilled_po(t, year_ago_str):
                vendor_ids.add(vid)
        elif card_filter == "overdue":
            if t.txn_type == "Bill" and t.balance_due and t.balance_due > 0 and t.txn_date and t.txn_date >= year_ago_str:
                if t.due_date:
                    try:
                        due = date.fromisoformat(t.due_date)
                        if due < today:
                            vendor_ids.add(vid)
                    except ValueError:
                        pass
        elif card_filter == "open_bills":
            if t.txn_type == "Bill" and t.balance_due and t.balance_due > 0 and t.txn_date and t.txn_date >= year_ago_str:
                vendor_ids.add(vid)
        elif card_filter == "paid":
            if t.txn_type == "Bill Payment" and t.txn_date and t.txn_date >= month_ago_str:
                vendor_ids.add(vid)
    return vendor_ids


@router.get("", response_model=VendorList)
def list_vendors(
    is_active: bool | None = None,
    card_filter: str | None = Query(default=None),
    db: Session = DbSession,
) -> VendorList:
    """List all vendors."""
    query = db.query(Vendor).filter(Vendor.company_id == DEFAULT_COMPANY_ID)

    if is_active is not None:
        query = query.filter(Vendor.is_active == is_active)

    vendors = query.order_by(Vendor.display_name).all()
    name_to_id = {v.display_name: v.id for v in vendors}
    open_balances = _compute_open_balances(db, vendor_name_to_id=name_to_id)

    # Apply card filter if specified
    if card_filter:
        allowed_ids = _get_card_filter_vendor_ids(db, card_filter)
        vendors = [v for v in vendors if v.id in allowed_ids]

    # Compute purchase order stats per vendor
    po_stats: dict[int, dict[str, float | int]] = {}
    if card_filter == "unbilled":
        year_ago_str = (date.today() - timedelta(days=365)).isoformat()
        po_txns = (
            db.query(Transaction)
            .filter(
                Transaction.company_id == DEFAULT_COMPANY_ID,
                Transaction.txn_type == "Purchase Order",
                Transaction.txn_date >= year_ago_str,
                # NULL status is an open PO (the MCP reports it as POStatus "Open").
                or_(Transaction.status.is_(None), Transaction.status != "Closed"),
            )
            .all()
        )
        for t in po_txns:
            if not t.vendor_id:
                continue
            if t.vendor_id not in po_stats:
                po_stats[t.vendor_id] = {"count": 0, "amount": 0.0}
            po_stats[t.vendor_id]["count"] += 1
            po_stats[t.vendor_id]["amount"] += abs(t.total)

    vendor_responses: list[VendorResponse] = []
    for v in vendors:
        resp = VendorResponse.model_validate(v)
        resp.open_balance = open_balances.get(v.id, 0.0)
        if v.id in po_stats:
            resp.open_purchase_orders = int(po_stats[v.id]["count"])
            resp.po_amount = po_stats[v.id]["amount"]
        vendor_responses.append(resp)

    return VendorList(
        vendors=vendor_responses,
        total=len(vendor_responses),
    )


@router.get("/{vendor_id}", response_model=VendorResponse)
def get_vendor(vendor_id: int, db: Session = DbSession) -> VendorResponse:
    """Get a single vendor by ID."""
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    name_to_id = {vendor.display_name: vendor.id}
    open_balances = _compute_open_balances(db, vendor_name_to_id=name_to_id)
    resp = VendorResponse.model_validate(vendor)
    resp.open_balance = open_balances.get(vendor.id, 0.0)
    return resp


@router.post("", response_model=VendorResponse, status_code=201)
def create_vendor(body: VendorCreate, db: Session = DbSession) -> VendorResponse:
    """Create a new vendor."""
    _get_company(db)
    vendor = Vendor(company_id=DEFAULT_COMPANY_ID, **body.model_dump())
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return VendorResponse.model_validate(vendor)


@router.patch("/{vendor_id}", response_model=VendorResponse)
def update_vendor(
    vendor_id: int, body: VendorUpdate, db: Session = DbSession
) -> VendorResponse:
    """Partially update a vendor."""
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(vendor, field, value)

    db.commit()
    db.refresh(vendor)
    return VendorResponse.model_validate(vendor)


@router.get(
    "/{vendor_id}/last-transaction",
    response_model=LastTransactionResponse | None,
)
def get_vendor_last_transaction(
    vendor_id: int,
    txn_type: str = "Bill",
    db: Session = DbSession,
) -> LastTransactionResponse | None:
    """Get the most recent transaction of a given type for a vendor (auto-recall)."""
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    # For expense recall, match multiple expense sub-types
    expense_types = [
        "Expense", "Cash Expense", "Credit Card Expense", "Credit Card Credit",
    ]
    type_filter = (
        Transaction.txn_type.in_(expense_types)
        if txn_type == "Expense"
        else Transaction.txn_type == txn_type
    )

    txn = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            type_filter,
            or_(
                Transaction.vendor_id == vendor_id,
                Transaction.payee_name == vendor.display_name,
            ),
        )
        .order_by(Transaction.txn_date.desc(), Transaction.id.desc())
        .first()
    )
    if not txn:
        return None

    # Build line items from transaction lines
    # Resolve item names for lines with item_id
    item_ids = [tl.item_id for tl in txn.lines if tl.item_id]
    item_name_map: dict[int, str] = {}
    if item_ids:
        items = db.query(Item.id, Item.name).filter(Item.id.in_(item_ids)).all()
        item_name_map = {i.id: i.name for i in items}

    line_items: list[LastTransactionLineItem] = []
    for tl in txn.lines:
        line_items.append(
            LastTransactionLineItem(
                category=tl.category,
                description=tl.description,
                amount=abs(tl.amount),
                billable=tl.billable,
                tax=tl.tax,
                customer_name=tl.customer_name,
                item_id=tl.item_id,
                item_name=item_name_map.get(tl.item_id) if tl.item_id else None,
                quantity=tl.quantity,
                unit_price=tl.unit_price,
            )
        )

    # If no stored lines, fall back to transaction-level category
    if not line_items:
        line_items.append(
            LastTransactionLineItem(
                category=txn.category,
                amount=abs(txn.total),
            )
        )

    return LastTransactionResponse(
        category=txn.category,
        total=abs(txn.total),
        memo=txn.memo,
        lines=line_items,
    )


class VendorTransactionItem(BaseModel):
    """A single transaction row for the vendor detail page."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    payee_name: str | None = None
    category: str | None = None
    total: float = 0.0
    balance_due: float = 0.0


class VendorTransactionsResponse(BaseModel):
    """Response for vendor transactions list."""

    transactions: list[VendorTransactionItem]
    total: int
    total_amount: float
    overdue_amount: float


def _parse_date_range(
    date_filter: str,
    from_date: str | None,
    to_date: str | None,
) -> tuple[str | None, str | None]:
    """Return (start_iso, end_iso) for a date preset or custom range."""
    from datetime import date as _date, timedelta

    today = _date.today()
    presets: dict[str, tuple[_date, _date]] = {
        "today": (today, today),
        "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
        "this_week": (today - timedelta(days=today.weekday()), today),
        "this_month": (_date(today.year, today.month, 1), today),
        "last_week": (
            today - timedelta(days=today.weekday() + 7),
            today - timedelta(days=today.weekday() + 1),
        ),
        "last_month": (
            _date(
                today.year if today.month > 1 else today.year - 1,
                today.month - 1 if today.month > 1 else 12,
                1,
            ),
            _date(today.year, today.month, 1) - timedelta(days=1),
        ),
        "last_3_months": (today - timedelta(days=90), today),
        "last_6_months": (today - timedelta(days=180), today),
        "last_12_months": (today - timedelta(days=365), today),
        "last_year": (_date(today.year - 1, 1, 1), _date(today.year - 1, 12, 31)),
        "this_year": (_date(today.year, 1, 1), _date(today.year, 12, 31)),
        "year_to_date": (_date(today.year, 1, 1), today),
    }
    if date_filter in presets:
        s, e = presets[date_filter]
        return s.isoformat(), e.isoformat()
    if date_filter == "custom" and from_date and to_date:
        return from_date, to_date
    return None, None


VENDOR_TXN_TYPE_MAP: dict[str, list[str]] = {
    "all": [],
    "bill": ["Bill"],
    "bill_payment": ["Bill Payment", "Bill Payment (Check)", "Bill Payment (Credit Card)"],
    "expense": ["Expense"],
    "check": ["Check"],
    "purchase_order": ["Purchase Order"],
    "vendor_credit": ["Vendor Credit"],
}


@router.get(
    "/{vendor_id}/transactions",
    response_model=VendorTransactionsResponse,
)
def get_vendor_transactions(
    vendor_id: int,
    txn_type: str = "all",
    date_filter: str = "last_12_months",
    from_date: str | None = None,
    to_date: str | None = None,
    status: str | None = None,
    delivery_method: str | None = None,
    category: str | None = None,
    db: Session = DbSession,
) -> VendorTransactionsResponse:
    """Get all transactions for a specific vendor."""
    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    query = (
        db.query(Transaction)
        .options(joinedload(Transaction.lines))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            or_(
                Transaction.vendor_id == vendor_id,
                Transaction.payee_name == vendor.display_name,
            ),
        )
    )

    # Transaction type filter
    type_list = VENDOR_TXN_TYPE_MAP.get(txn_type, [])
    if type_list:
        query = query.filter(Transaction.txn_type.in_(type_list))

    # Date filter
    start_iso, end_iso = _parse_date_range(date_filter, from_date, to_date)
    if start_iso:
        query = query.filter(Transaction.txn_date >= start_iso)
    if end_iso:
        query = query.filter(Transaction.txn_date <= end_iso)

    # Delivery method filter
    _DELIVERY_METHOD_MAP: dict[str, str] = {
        "print_later": "Print later",
        "send_later": "Send later",
        "none": "None",
    }
    if delivery_method and delivery_method != "any":
        mapped = _DELIVERY_METHOD_MAP.get(delivery_method)
        if mapped is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported delivery_method: {delivery_method}",
            )
        query = query.filter(Transaction.delivery_method == mapped)

    # Category filter (partial, case-insensitive — matches transaction or line-item category)
    if category:
        query = (
            query.outerjoin(TransactionLine, TransactionLine.transaction_id == Transaction.id)
            .filter(
                or_(
                    Transaction.category.ilike(f"%{category}%"),
                    TransactionLine.category.ilike(f"%{category}%"),
                )
            )
            .distinct()
        )

    # Status filter
    if status and status != "all":
        if status == "open":
            query = query.filter(
                Transaction.txn_type == "Bill", Transaction.balance_due > 0
            )
        elif status == "paid":
            query = query.filter(Transaction.txn_type == "Bill Payment")
        elif status == "overdue":
            from datetime import date as _date

            query = query.filter(
                Transaction.txn_type == "Bill",
                Transaction.balance_due > 0,
                Transaction.due_date < _date.today().isoformat(),
            )

    txns = query.order_by(
        Transaction.txn_date.desc(), Transaction.id.desc()
    ).all()

    items: list[VendorTransactionItem] = []
    total_amount = 0.0
    overdue_amount = 0.0
    for t in txns:
        signed_total = _signed_vendor_amount(t.txn_type, t.total)
        items.append(
            VendorTransactionItem(
                id=t.id,
                txn_date=t.txn_date,
                txn_type=t.txn_type,
                txn_number=t.txn_number,
                payee_name=t.payee_name or vendor.display_name,
                category=t.category,
                total=signed_total,
                balance_due=t.balance_due,
            )
        )
        total_amount += signed_total
        if t.txn_type == "Bill" and t.balance_due > 0 and t.due_date:
            from datetime import date

            try:
                due = date.fromisoformat(t.due_date)
                if due < date.today():
                    overdue_amount += t.balance_due
            except ValueError:
                pass

    return VendorTransactionsResponse(
        transactions=items,
        total=len(items),
        total_amount=total_amount,
        overdue_amount=overdue_amount,
    )


class MergeVendorsRequest(BaseModel):
    """Request body for merging vendors."""

    target_vendor_id: int


@router.post("/{vendor_id}/merge", response_model=VendorResponse)
def merge_vendors(
    vendor_id: int, body: MergeVendorsRequest, db: Session = DbSession
) -> VendorResponse:
    """Merge source vendor into target vendor.

    Reassigns all transactions from source to target, then marks source inactive.
    """
    source = (
        db.query(Vendor)
        .filter(Vendor.id == vendor_id, Vendor.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not source:
        raise HTTPException(status_code=404, detail="Source vendor not found")

    target = (
        db.query(Vendor)
        .filter(
            Vendor.id == body.target_vendor_id,
            Vendor.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Target vendor not found")

    # Reassign all transactions from source to target
    db.query(Transaction).filter(
        Transaction.company_id == DEFAULT_COMPANY_ID,
        or_(
            Transaction.vendor_id == vendor_id,
            Transaction.payee_name == source.display_name,
        ),
    ).update(
        {
            Transaction.vendor_id: target.id,
            Transaction.payee_name: target.display_name,
        },
        synchronize_session="fetch",
    )

    # Mark source as inactive
    source.is_active = False

    db.commit()
    db.refresh(source)
    return VendorResponse.model_validate(source)
