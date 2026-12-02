"""Refund Receipt API routes — full CRUD with transaction sync."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, subqueryload

from app.api.deps import DbSession
from app.api.transactions import unlink_source_references
from app.models.account import Account
from app.models.number_counter import NumberCounter
from app.models.refund_receipt import RefundReceipt, RefundReceiptLine
from app.models.transaction import Transaction, TransactionLine
from app.schemas.refund_receipt import (
    NextRefundReceiptNumberResponse,
    RefundReceiptCreate,
    RefundReceiptLineResponse,
    RefundReceiptList,
    RefundReceiptResponse,
    RefundReceiptUpdate,
)
from app.services.register_sync import (
    sync_register_on_create,
    sync_register_on_delete,
    sync_register_on_update,
)

router = APIRouter(prefix="/refund-receipts", tags=["refund-receipts"])

DEFAULT_COMPANY_ID = 1

REFUND_RECEIPT_ENTITY_TYPE = "refund_receipt"


def _rr_to_response(rr: RefundReceipt) -> RefundReceiptResponse:
    return RefundReceiptResponse.model_validate(rr)


# ── Number allocation ─────────────────────────────────────────────────────


def _ensure_counter_seeded(db: Session) -> None:
    """Ensure the counter row exists, seeding from existing data if needed."""
    existing = (
        db.query(NumberCounter)
        .filter(
            NumberCounter.company_id == DEFAULT_COMPANY_ID,
            NumberCounter.entity_type == REFUND_RECEIPT_ENTITY_TYPE,
        )
        .first()
    )
    if existing:
        return

    rr_nums = (
        db.query(RefundReceipt.refund_receipt_number)
        .filter(
            RefundReceipt.company_id == DEFAULT_COMPANY_ID,
            RefundReceipt.refund_receipt_number.isnot(None),
        )
        .all()
    )
    txn_nums = (
        db.query(Transaction.txn_number)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Refund",
            Transaction.txn_number.isnot(None),
        )
        .all()
    )
    all_nums = {r[0] for r in rr_nums if r[0]} | {r[0] for r in txn_nums if r[0]}
    numeric = [int(n) for n in all_nums if n.isdigit()]
    seed_value = max(numeric, default=1000)

    db.add(
        NumberCounter(
            company_id=DEFAULT_COMPANY_ID,
            entity_type=REFUND_RECEIPT_ENTITY_TYPE,
            last_value=seed_value,
        )
    )
    db.flush()


def _allocate_next_rr_number(db: Session) -> str:
    """Atomically increment the counter and return the next number."""
    _ensure_counter_seeded(db)

    db.execute(
        text(
            "UPDATE number_counters "
            "SET last_value = last_value + 1 "
            "WHERE company_id = :cid AND entity_type = :etype"
        ),
        {"cid": DEFAULT_COMPANY_ID, "etype": REFUND_RECEIPT_ENTITY_TYPE},
    )
    row = (
        db.query(NumberCounter.last_value)
        .filter(
            NumberCounter.company_id == DEFAULT_COMPANY_ID,
            NumberCounter.entity_type == REFUND_RECEIPT_ENTITY_TYPE,
        )
        .one()
    )
    return str(row[0])


def _peek_next_rr_number(db: Session) -> str:
    """Return the next number without consuming it (for preview only)."""
    _ensure_counter_seeded(db)
    row = (
        db.query(NumberCounter.last_value)
        .filter(
            NumberCounter.company_id == DEFAULT_COMPANY_ID,
            NumberCounter.entity_type == REFUND_RECEIPT_ENTITY_TYPE,
        )
        .one()
    )
    return str(row[0] + 1)


# ── Financial helpers ─────────────────────────────────────────────────────


def _round2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


def _to_decimal(value: float | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _recompute_financials(rr: RefundReceipt) -> None:
    """Server-side recompute of subtotal, tax, total, balance_due."""
    for line in rr.lines:
        line.amount = _round2(_to_decimal(line.quantity) * _to_decimal(line.unit_price))

    rr.subtotal = _round2(
        sum(
            (_to_decimal(ln.amount) for ln in rr.lines if ln.line_type == "item"),
            Decimal("0.00"),
        )
    )

    discount_value = _to_decimal(rr.discount_value)
    if rr.discount_type == "percent":
        discount = _round2(rr.subtotal * discount_value / Decimal("100"))
    else:
        discount = _round2(discount_value)

    taxable_line_total = _round2(
        sum(
            (_to_decimal(ln.amount) for ln in rr.lines if ln.line_type == "item" and ln.tax),
            Decimal("0.00"),
        )
    )
    discount_ratio = (rr.subtotal - discount) / rr.subtotal if rr.subtotal > 0 else Decimal("0")
    taxable_subtotal = _round2(taxable_line_total * discount_ratio)
    rr.tax_amount = _round2(
        taxable_subtotal * _to_decimal(rr.tax_rate_percent) / Decimal("100")
    ) if taxable_subtotal > 0 else Decimal("0")
    rr.total = _round2(rr.subtotal - discount + rr.tax_amount)
    rr.balance_due = rr.total


def _validate_rr_payload(rr: RefundReceipt) -> None:
    """Validate financial invariants; raise 422 on failure."""
    if rr.discount_type not in ("percent", "dollar", "amount"):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid discount_type '{rr.discount_type}'; "
                "must be 'percent' or 'dollar'."
            ),
        )
    if rr.discount_value < 0:
        raise HTTPException(
            status_code=422, detail="discount_value must not be negative."
        )
    if rr.tax_rate_percent < 0:
        raise HTTPException(
            status_code=422, detail="tax_rate_percent must not be negative."
        )


# ── Transaction sync ──────────────────────────────────────────────────────


def _sync_transaction(db: Session, rr: RefundReceipt) -> Transaction:
    """Create or update the matching transaction record."""
    if rr.transaction_id:
        txn = (
            db.query(Transaction)
            .filter(Transaction.id == rr.transaction_id)
            .first()
        )
        if txn:
            txn.txn_date = rr.refund_receipt_date
            txn.customer_id = rr.customer_id
            txn.txn_number = rr.refund_receipt_number
            txn.subtotal = rr.subtotal
            txn.tax_amount = rr.tax_amount
            txn.total = rr.total
            txn.balance_due = rr.balance_due
            txn.status = rr.status
            txn.memo = rr.memo_on_statement
            txn.delivery_method = rr.payment_method_name
            if rr.refund_from_account_id is not None:
                txn.account_id = rr.refund_from_account_id
            for old_line in txn.lines:
                db.delete(old_line)
            db.flush()
            for rr_line in rr.lines:
                if rr_line.line_type == "item":
                    db.add(
                        TransactionLine(
                            transaction_id=txn.id,
                            line_number=rr_line.line_number,
                            item_id=rr_line.item_id,
                            description=rr_line.description,
                            quantity=rr_line.quantity,
                            unit_price=rr_line.unit_price,
                            amount=rr_line.amount,
                        )
                    )
            return txn

    ar_account = (
        db.query(Account)
        .filter(
            Account.company_id == DEFAULT_COMPANY_ID,
            Account.account_type == "Accounts receivable (A/R)",
        )
        .first()
    )

    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Refund",
        txn_number=rr.refund_receipt_number,
        txn_date=rr.refund_receipt_date,
        customer_id=rr.customer_id,
        account_id=rr.refund_from_account_id if rr.refund_from_account_id is not None else (ar_account.id if ar_account else None),
        subtotal=rr.subtotal,
        tax_amount=rr.tax_amount,
        total=rr.total,
        balance_due=rr.balance_due,
        status=rr.status,
        memo=rr.memo_on_statement,
        delivery_method=rr.payment_method_name,
    )
    db.add(txn)
    db.flush()

    rr.transaction_id = txn.id
    db.flush()

    for rr_line in rr.lines:
        if rr_line.line_type == "item":
            db.add(
                TransactionLine(
                    transaction_id=txn.id,
                    line_number=rr_line.line_number,
                    item_id=rr_line.item_id,
                    description=rr_line.description,
                    quantity=rr_line.quantity,
                    unit_price=rr_line.unit_price,
                    amount=rr_line.amount,
                )
            )

    return txn


# ── Endpoints ─────────────────────────────────────────────────────────────


@router.get("/next-number", response_model=NextRefundReceiptNumberResponse)
def get_next_rr_number(
    db: Session = DbSession,
) -> NextRefundReceiptNumberResponse:
    """Return the next available refund receipt number (preview)."""
    return NextRefundReceiptNumberResponse(next_number=_peek_next_rr_number(db))


@router.post("", response_model=RefundReceiptResponse, status_code=201)
def create_refund_receipt(
    body: RefundReceiptCreate, db: Session = DbSession
) -> RefundReceiptResponse:
    """Create a new refund receipt and sync to transactions table."""
    max_retries = 2
    for attempt in range(max_retries):
        try:
            lines_data = body.lines
            rr_data = body.model_dump(exclude={"lines"})

            rr = RefundReceipt(company_id=DEFAULT_COMPANY_ID, **rr_data)
            db.add(rr)
            db.flush()

            if not rr.refund_receipt_number:
                rr.refund_receipt_number = _allocate_next_rr_number(db)
                db.flush()

            for line_payload in lines_data:
                line = RefundReceiptLine(
                    refund_receipt_id=rr.id, **line_payload.model_dump()
                )
                db.add(line)
            db.flush()
            db.refresh(rr)

            _recompute_financials(rr)
            _validate_rr_payload(rr)
            db.flush()

            txn = _sync_transaction(db, rr)
            sync_register_on_create(db, txn)

            db.commit()
            db.refresh(rr)
            return _rr_to_response(rr)
        except IntegrityError:
            db.rollback()
            if attempt >= max_retries - 1:
                raise HTTPException(
                    status_code=409,
                    detail="Could not allocate a unique refund receipt number.",
                ) from None
    raise HTTPException(
        status_code=409,
        detail="Could not allocate a unique refund receipt number.",
    )


@router.get("", response_model=RefundReceiptList)
def list_refund_receipts(db: Session = DbSession) -> RefundReceiptList:
    """List all refund receipts for the current company."""
    rrs = (
        db.query(RefundReceipt)
        .filter(RefundReceipt.company_id == DEFAULT_COMPANY_ID)
        .order_by(RefundReceipt.created_at.desc())
        .all()
    )
    return RefundReceiptList(
        refund_receipts=[_rr_to_response(r) for r in rrs],
        total=len(rrs),
    )


@router.get(
    "/by-transaction/{transaction_id}", response_model=RefundReceiptResponse
)
def get_refund_receipt_by_transaction(
    transaction_id: int, db: Session = DbSession
) -> RefundReceiptResponse:
    """Get a refund receipt by its linked transaction_id."""
    rr = (
        db.query(RefundReceipt)
        .filter(
            RefundReceipt.transaction_id == transaction_id,
            RefundReceipt.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rr:
        # Seeded refunds exist only as generic `transactions` rows with no detail
        # record, so fall back to projecting the transaction. Without this the
        # edit form silently renders blank.
        return _refund_receipt_from_transaction(transaction_id, db)
    return _rr_to_response(rr)


def _refund_receipt_from_transaction(
    transaction_id: int, db: Session
) -> RefundReceiptResponse:
    """Project a `transactions` row as a refund receipt for read-only editing."""
    txn = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines).joinedload(TransactionLine.item))
        .filter(
            Transaction.id == transaction_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Refund",
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Refund receipt not found")

    customer = txn.customer
    total = abs(txn.total or 0.0)
    lines = [
        RefundReceiptLineResponse(
            id=line.id,
            refund_receipt_id=txn.id,
            line_number=line.line_number,
            line_type="item",
            item_id=line.item_id,
            item_name=line.item.name if line.item else None,
            sku=None,
            description=line.description,
            quantity=line.quantity or 0.0,
            unit_price=line.unit_price or 0.0,
            amount=abs(line.amount or 0.0),
            tax=bool(line.tax),
        )
        for line in sorted(txn.lines, key=lambda item: item.line_number)
    ]

    return RefundReceiptResponse(
        id=txn.id,
        company_id=txn.company_id,
        transaction_id=txn.id,
        customer_id=txn.customer_id,
        customer_name=customer.display_name if customer else txn.payee_name,
        customer_email=customer.email if customer else None,
        bill_to=None,
        refund_receipt_number=txn.txn_number,
        refund_receipt_date=txn.txn_date,
        location_of_sale=txn.location,
        status=txn.status or "Paid",
        payment_method_id=txn.payment_method_id,
        payment_method_name=None,
        refund_from_account_id=txn.account_id,
        refund_from_account_name=txn.account.name if txn.account else None,
        check_no=txn.reference_no,
        print_later=False,
        subtotal=abs(txn.subtotal or 0.0) or total,
        discount_value=0.0,
        discount_type="percent",
        discount_after_tax=False,
        tax_rate_name=None,
        tax_rate_percent=0.0,
        tax_amount=abs(txn.tax_amount or 0.0),
        tax_amount_manual=None,
        total=total,
        balance_due=abs(txn.balance_due or 0.0),
        note_to_customer=txn.memo,
        memo_on_statement=None,
        lines=lines,
        created_at=txn.created_at,
        updated_at=txn.updated_at,
    )


@router.get("/{refund_receipt_id}", response_model=RefundReceiptResponse)
def get_refund_receipt(
    refund_receipt_id: int, db: Session = DbSession
) -> RefundReceiptResponse:
    """Get a single refund receipt by its primary key ID."""
    rr = (
        db.query(RefundReceipt)
        .filter(
            RefundReceipt.id == refund_receipt_id,
            RefundReceipt.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rr:
        raise HTTPException(status_code=404, detail="Refund receipt not found")
    return _rr_to_response(rr)


@router.patch("/{refund_receipt_id}", response_model=RefundReceiptResponse)
def update_refund_receipt(
    refund_receipt_id: int,
    body: RefundReceiptUpdate,
    db: Session = DbSession,
) -> RefundReceiptResponse:
    """Update a refund receipt and sync to transactions table."""
    rr = (
        db.query(RefundReceipt)
        .filter(
            RefundReceipt.id == refund_receipt_id,
            RefundReceipt.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rr:
        raise HTTPException(status_code=404, detail="Refund receipt not found")

    update_data = body.model_dump(exclude_unset=True)
    lines_data = update_data.pop("lines", None)

    for field, value in update_data.items():
        setattr(rr, field, value)
    db.flush()

    if lines_data is not None:
        for old_line in list(rr.lines):
            db.delete(old_line)
        db.flush()
        for line_payload in lines_data:
            line = RefundReceiptLine(refund_receipt_id=rr.id, **line_payload)
            db.add(line)
        db.flush()
        db.refresh(rr)

    _recompute_financials(rr)
    _validate_rr_payload(rr)
    db.flush()

    txn = _sync_transaction(db, rr)
    db.flush()
    sync_register_on_update(db, txn)

    db.commit()
    db.refresh(rr)
    return _rr_to_response(rr)


@router.delete("/{refund_receipt_id}", status_code=204)
def delete_refund_receipt(
    refund_receipt_id: int, db: Session = DbSession
) -> None:
    """Delete a refund receipt and its linked transaction."""
    rr = (
        db.query(RefundReceipt)
        .filter(
            RefundReceipt.id == refund_receipt_id,
            RefundReceipt.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rr:
        raise HTTPException(status_code=404, detail="Refund receipt not found")

    if rr.transaction_id:
        txn = (
            db.query(Transaction)
            .filter(Transaction.id == rr.transaction_id)
            .first()
        )
        if txn:
            sync_register_on_delete(db, txn)
            # Break the two links to this mirror row before deleting it. The document's
            # own `transaction_id` is a real FOREIGN KEY and nothing told SQLAlchemy the
            # document depends on its mirror, so the pair was flushed in table order and
            # the parent went first — every seeded invoice (28/28) and sales receipt
            # (4/4) was undeletable, while a freshly created one happened to flush the
            # other way round, which is why no gate ever saw it. `source_txn_id` carries
            # no constraint and so was left DANGLING instead.
            rr.transaction_id = None
            unlink_source_references(db, txn.id)
            db.flush()
            db.delete(txn)

    db.delete(rr)
    db.commit()
