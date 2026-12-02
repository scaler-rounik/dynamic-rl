"""Credit Memo API routes — full CRUD with transaction sync."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, subqueryload

from app.api.deps import DbSession
from app.api.transactions import unlink_source_references
from app.models.account import Account
from app.models.credit_memo import CreditMemo, CreditMemoLine
from app.models.number_counter import NumberCounter
from app.models.transaction import Transaction, TransactionLine
from app.schemas.credit_memo import (
    CreditMemoCreate,
    CreditMemoLineResponse,
    CreditMemoList,
    CreditMemoPaymentInfo,
    CreditMemoResponse,
    CreditMemoUpdate,
    NextCreditMemoNumberResponse,
)
from app.services.register_sync import (
    sync_register_on_create,
    sync_register_on_delete,
    sync_register_on_update,
)

router = APIRouter(prefix="/credit-memos", tags=["credit-memos"])

DEFAULT_COMPANY_ID = 1

CREDIT_MEMO_ENTITY_TYPE = "credit_memo"


def _cm_to_response(cm: CreditMemo) -> CreditMemoResponse:
    return CreditMemoResponse.model_validate(cm)


def _ensure_counter_seeded(db: Session) -> None:
    """Ensure the counter row exists, seeding from existing data if needed."""
    existing = (
        db.query(NumberCounter)
        .filter(
            NumberCounter.company_id == DEFAULT_COMPANY_ID,
            NumberCounter.entity_type == CREDIT_MEMO_ENTITY_TYPE,
        )
        .first()
    )
    if existing:
        return

    # Seed from the max existing number across both tables
    cm_nums = (
        db.query(CreditMemo.credit_memo_number)
        .filter(
            CreditMemo.company_id == DEFAULT_COMPANY_ID,
            CreditMemo.credit_memo_number.isnot(None),
        )
        .all()
    )
    txn_nums = (
        db.query(Transaction.txn_number)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Credit Memo",
            Transaction.txn_number.isnot(None),
        )
        .all()
    )
    all_nums = {r[0] for r in cm_nums if r[0]} | {r[0] for r in txn_nums if r[0]}
    numeric = [int(n) for n in all_nums if n.isdigit()]
    seed_value = max(numeric, default=1000)

    db.add(
        NumberCounter(
            company_id=DEFAULT_COMPANY_ID,
            entity_type=CREDIT_MEMO_ENTITY_TYPE,
            last_value=seed_value,
        )
    )
    db.flush()


def _allocate_next_cm_number(db: Session) -> str:
    """Atomically increment the counter and return the next number."""
    _ensure_counter_seeded(db)

    # Atomic UPDATE + read-back for SQLite
    db.execute(
        text(
            "UPDATE number_counters "
            "SET last_value = last_value + 1 "
            "WHERE company_id = :cid AND entity_type = :etype"
        ),
        {"cid": DEFAULT_COMPANY_ID, "etype": CREDIT_MEMO_ENTITY_TYPE},
    )
    row = (
        db.query(NumberCounter.last_value)
        .filter(
            NumberCounter.company_id == DEFAULT_COMPANY_ID,
            NumberCounter.entity_type == CREDIT_MEMO_ENTITY_TYPE,
        )
        .one()
    )
    return str(row[0])


def _peek_next_cm_number(db: Session) -> str:
    """Return the next number without consuming it (for preview only)."""
    _ensure_counter_seeded(db)
    row = (
        db.query(NumberCounter.last_value)
        .filter(
            NumberCounter.company_id == DEFAULT_COMPANY_ID,
            NumberCounter.entity_type == CREDIT_MEMO_ENTITY_TYPE,
        )
        .one()
    )
    return str(row[0] + 1)


def _round2(value: Decimal) -> Decimal:
    """Round to 2 decimal places for currency."""
    return value.quantize(Decimal("0.01"))


def _to_decimal(value: float | Decimal) -> Decimal:
    """Coerce a float or Decimal to Decimal."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _compute_line_amount(line: CreditMemoLine) -> Decimal:
    """Recompute a single line's amount from quantity * unit_price."""
    return _round2(_to_decimal(line.quantity) * _to_decimal(line.unit_price))


def _recompute_financials(cm: CreditMemo) -> None:
    """Server-side recompute of subtotal, tax, total, balance_due."""
    for line in cm.lines:
        line.amount = _compute_line_amount(line)

    cm.subtotal = _round2(
        sum(
            (_to_decimal(ln.amount) for ln in cm.lines if ln.line_type == "item"),
            Decimal("0.00"),
        )
    )

    # Apply discount
    discount_value = _to_decimal(cm.discount_value)
    if cm.discount_type == "percent":
        discount = _round2(cm.subtotal * discount_value / Decimal("100"))
    else:
        discount = _round2(discount_value)

    taxable_line_total = _round2(
        sum(
            (_to_decimal(ln.amount) for ln in cm.lines if ln.line_type == "item" and ln.tax),
            Decimal("0.00"),
        )
    )
    discount_ratio = (cm.subtotal - discount) / cm.subtotal if cm.subtotal > 0 else Decimal("0")
    taxable_subtotal = _round2(taxable_line_total * discount_ratio)
    cm.tax_amount = _round2(
        taxable_subtotal * _to_decimal(cm.tax_rate_percent) / Decimal("100")
    ) if taxable_subtotal > 0 else Decimal("0")

    cm.total = _round2(
        cm.subtotal - discount + cm.tax_amount + _to_decimal(cm.shipping_amount)
    )
    cm.balance_due = cm.total


def _validate_cm_payload(cm: CreditMemo) -> None:
    """Validate status and financial invariants; raise 422 on failure."""
    if cm.discount_type not in ("percent", "dollar", "amount"):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid discount_type '{cm.discount_type}'; must be 'percent' or 'dollar'.",
        )
    if cm.discount_value < 0:
        raise HTTPException(status_code=422, detail="discount_value must not be negative.")
    if cm.tax_rate_percent < 0:
        raise HTTPException(status_code=422, detail="tax_rate_percent must not be negative.")
    if cm.shipping_amount < 0:
        raise HTTPException(status_code=422, detail="shipping_amount must not be negative.")
    if cm.total < 0:
        raise HTTPException(status_code=422, detail="Discount causes a negative total; reduce the discount amount.")
    if cm.balance_due < 0:
        raise HTTPException(status_code=422, detail="Discount causes a negative balance due; reduce the discount amount.")

    # Normalize status based on balance
    if cm.balance_due <= 0:
        cm.status = "Applied"
    elif cm.status in ("Closed", "Applied"):
        cm.status = "Unapplied"
    elif cm.status == "Open":
        cm.status = "Unapplied"


def _sync_transaction(db: Session, cm: CreditMemo) -> Transaction:
    """Create or update the matching transaction record."""
    if cm.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == cm.transaction_id).first()
        if txn:
            txn.txn_date = cm.credit_memo_date
            txn.customer_id = cm.customer_id
            txn.txn_number = cm.credit_memo_number
            txn.subtotal = cm.subtotal
            txn.tax_amount = cm.tax_amount
            txn.total = cm.total
            txn.balance_due = cm.balance_due
            txn.status = cm.status
            txn.memo = cm.memo_on_statement or cm.note_to_customer
            for old_line in txn.lines:
                db.delete(old_line)
            db.flush()
            for cm_line in cm.lines:
                if cm_line.line_type == "item":
                    db.add(TransactionLine(
                        transaction_id=txn.id,
                        line_number=cm_line.line_number,
                        item_id=cm_line.item_id,
                        description=cm_line.description,
                        quantity=cm_line.quantity,
                        unit_price=cm_line.unit_price,
                        amount=cm_line.amount,
                    ))
            return txn

    # Auto-assign Accounts Receivable account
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
        txn_type="Credit Memo",
        txn_number=cm.credit_memo_number,
        txn_date=cm.credit_memo_date,
        customer_id=cm.customer_id,
        account_id=ar_account.id if ar_account else None,
        subtotal=cm.subtotal,
        tax_amount=cm.tax_amount,
        total=cm.total,
        balance_due=cm.balance_due,
        status=cm.status,
        memo=cm.memo_on_statement or cm.note_to_customer,
    )
    db.add(txn)
    db.flush()

    cm.transaction_id = txn.id
    db.flush()

    for cm_line in cm.lines:
        if cm_line.line_type == "item":
            db.add(TransactionLine(
                transaction_id=txn.id,
                line_number=cm_line.line_number,
                item_id=cm_line.item_id,
                description=cm_line.description,
                quantity=cm_line.quantity,
                unit_price=cm_line.unit_price,
                amount=cm_line.amount,
            ))

    return txn


# ── Endpoints ──────────────────────────────────────────────────────────────


class OutstandingCreditMemoItem(BaseModel):
    """A credit memo available to apply against a payment."""

    id: int
    transaction_id: int | None
    credit_memo_number: str | None
    credit_memo_date: str | None
    total: float
    balance_due: float


@router.get("/outstanding")
def get_outstanding_credit_memos(
    customer_id: int,
    db: Session = DbSession,
) -> list[OutstandingCreditMemoItem]:
    """Return open credit memos for a customer (balance_due > 0)."""
    cms = (
        db.query(CreditMemo)
        .filter(
            CreditMemo.company_id == DEFAULT_COMPANY_ID,
            CreditMemo.customer_id == customer_id,
            CreditMemo.balance_due > 0,
        )
        .order_by(CreditMemo.credit_memo_date.asc())
        .all()
    )
    return [
        OutstandingCreditMemoItem(
            id=cm.id,
            transaction_id=cm.transaction_id,
            credit_memo_number=cm.credit_memo_number,
            credit_memo_date=cm.credit_memo_date,
            total=cm.total,
            balance_due=cm.balance_due,
        )
        for cm in cms
    ]


@router.get("/next-number", response_model=NextCreditMemoNumberResponse)
def get_next_cm_number(db: Session = DbSession) -> NextCreditMemoNumberResponse:
    """Return the next available credit memo number (preview, not consumed)."""
    return NextCreditMemoNumberResponse(next_number=_peek_next_cm_number(db))


@router.post("", response_model=CreditMemoResponse, status_code=201)
def create_credit_memo(
    body: CreditMemoCreate, db: Session = DbSession
) -> CreditMemoResponse:
    """Create a new credit memo and sync to transactions table."""
    max_retries = 2
    for attempt in range(max_retries):
        try:
            lines_data = body.lines
            cm_data = body.model_dump(exclude={"lines"})

            cm = CreditMemo(company_id=DEFAULT_COMPANY_ID, **cm_data)
            db.add(cm)
            db.flush()

            if not cm.credit_memo_number:
                cm.credit_memo_number = _allocate_next_cm_number(db)
                db.flush()

            for line_payload in lines_data:
                line = CreditMemoLine(
                    credit_memo_id=cm.id, **line_payload.model_dump()
                )
                db.add(line)
            db.flush()
            db.refresh(cm)

            _recompute_financials(cm)
            _validate_cm_payload(cm)
            db.flush()

            txn = _sync_transaction(db, cm)
            sync_register_on_create(db, txn)

            # Auto-apply this credit memo to outstanding invoices
            if cm.customer_id and float(cm.balance_due) > 0:
                from app.services.credit_application import apply_credit_memo_to_invoices
                apply_credit_memo_to_invoices(db, cm)
                # Re-sync transaction and register after auto-apply mutated balances
                txn = _sync_transaction(db, cm)
                sync_register_on_update(db, txn)
                db.flush()

            db.commit()
            db.refresh(cm)
            return _cm_to_response(cm)
        except IntegrityError as exc:
            db.rollback()
            is_cm_number = "credit_memo_number" in str(exc).lower() or "uq_credit_memos_company_cm_number" in str(exc).lower()
            if not is_cm_number:
                raise HTTPException(
                    status_code=400,
                    detail=f"Integrity error: {exc.orig}",
                ) from None
            if attempt >= max_retries - 1:
                raise HTTPException(
                    status_code=409,
                    detail="Could not allocate a unique credit memo number.",
                ) from None
    raise HTTPException(
        status_code=409,
        detail="Could not allocate a unique credit memo number.",
    )


@router.get("", response_model=CreditMemoList)
def list_credit_memos(db: Session = DbSession) -> CreditMemoList:
    """List all credit memos for the current company."""
    cms = (
        db.query(CreditMemo)
        .filter(CreditMemo.company_id == DEFAULT_COMPANY_ID)
        .order_by(CreditMemo.created_at.desc())
        .all()
    )
    return CreditMemoList(
        credit_memos=[_cm_to_response(c) for c in cms],
        total=len(cms),
    )


def _iso_to_mdy(date_str: str | None) -> str | None:
    """Convert YYYY-MM-DD to MM/DD/YYYY for frontend."""
    if not date_str:
        return None
    parts = date_str.split("-")
    if len(parts) == 3 and len(parts[0]) == 4:
        return f"{parts[1]}/{parts[2]}/{parts[0]}"
    return date_str


@router.get("/{credit_memo_id}/linked-payments")
def get_credit_memo_linked_payments(
    credit_memo_id: int, db: Session = DbSession
) -> list[CreditMemoPaymentInfo]:
    """Return payments that applied credit from this credit memo."""
    cm = (
        db.query(CreditMemo)
        .filter(CreditMemo.id == credit_memo_id, CreditMemo.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not cm:
        raise HTTPException(status_code=404, detail="Credit memo not found")
    if not cm.transaction_id:
        return []

    # Find payment transactions with credit_source lines pointing to this CM
    credit_source_tag = f"credit_source:{cm.transaction_id}"
    source_lines = (
        db.query(TransactionLine)
        .filter(TransactionLine.description == credit_source_tag)
        .all()
    )
    if source_lines:
        payment_ids = list({tl.transaction_id for tl in source_lines})
        amount_map: dict[int, float] = {}
        for tl in source_lines:
            amount_map[tl.transaction_id] = amount_map.get(tl.transaction_id, 0.0) + (tl.amount or 0.0)

        payments = (
            db.query(Transaction)
            .filter(
                Transaction.id.in_(payment_ids),
                Transaction.company_id == DEFAULT_COMPANY_ID,
                Transaction.status != "Voided",
            )
            .order_by(Transaction.txn_date.asc())
            .all()
        )
        return [
            CreditMemoPaymentInfo(
                id=p.id,
                txn_number=p.txn_number,
                txn_date=_iso_to_mdy(p.txn_date) or p.txn_date,
                amount_applied=amount_map.get(p.id, p.total),
            )
            for p in payments
        ]

    # Fallback for older data without credit_source lines:
    # Find auto-payments for this customer, then only include those
    # that have NO credit_source line (truly legacy) or whose credit_source
    # matches this CM.
    auto_memo = "Created by QB Online to link credits to charges."
    fallback = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Payment",
            Transaction.customer_id == cm.customer_id,
            Transaction.memo == auto_memo,
            Transaction.status != "Voided",
        )
        .order_by(Transaction.txn_date.asc())
        .all()
    )
    result: list[CreditMemoPaymentInfo] = []
    for p in fallback:
        # Check all lines for this payment
        all_lines = (
            db.query(TransactionLine)
            .filter(TransactionLine.transaction_id == p.id)
            .all()
        )
        # If the payment has a credit_source line for a DIFFERENT CM, skip it
        has_credit_source = False
        for tl in all_lines:
            if tl.description and tl.description.startswith("credit_source:"):
                has_credit_source = True
                # If it points to a different CM, this payment doesn't belong to us
                if tl.description != f"credit_source:{cm.transaction_id}":
                    break
        else:
            # No break — either no credit_source or it matches our CM
            if has_credit_source:
                # Already handled by the primary path above; skip
                continue
            # Truly legacy: sum credit_application lines as the applied amount
            ca_lines = [tl for tl in all_lines if tl.description and tl.description.startswith("credit_application:")]
            amt = sum(tl.amount or 0.0 for tl in ca_lines) if ca_lines else (p.total or 0.0)
            if amt > 0:
                result.append(CreditMemoPaymentInfo(
                    id=p.id,
                    txn_number=p.txn_number,
                    txn_date=_iso_to_mdy(p.txn_date) or p.txn_date,
                    amount_applied=amt,
                ))
            continue
        # The for-loop broke — credit_source points to a different CM; skip this payment
    return result


@router.get("/by-transaction/{transaction_id}", response_model=CreditMemoResponse)
def get_credit_memo_by_transaction(
    transaction_id: int, db: Session = DbSession
) -> CreditMemoResponse:
    """Get a credit memo by its linked transaction_id."""
    cm = (
        db.query(CreditMemo)
        .filter(
            CreditMemo.transaction_id == transaction_id,
            CreditMemo.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not cm:
        # Seeded credit memos exist only as generic `transactions` rows with no
        # detail record, so fall back to projecting the transaction. Without
        # this the edit form silently renders blank.
        return _credit_memo_from_transaction(transaction_id, db)
    return _cm_to_response(cm)


def _credit_memo_from_transaction(
    transaction_id: int, db: Session
) -> CreditMemoResponse:
    """Project a `transactions` row as a credit memo for read-only editing."""
    txn = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines).joinedload(TransactionLine.item))
        .filter(
            Transaction.id == transaction_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Credit Memo",
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Credit memo not found")

    customer = txn.customer
    total = abs(txn.total or 0.0)
    lines = [
        CreditMemoLineResponse(
            id=line.id,
            credit_memo_id=txn.id,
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

    return CreditMemoResponse(
        id=txn.id,
        company_id=txn.company_id,
        transaction_id=txn.id,
        customer_id=txn.customer_id,
        customer_name=customer.display_name if customer else txn.payee_name,
        customer_email=customer.email if customer else None,
        bill_to=None,
        credit_memo_number=txn.txn_number,
        credit_memo_date=txn.txn_date,
        status=txn.status or "Open",
        subtotal=abs(txn.subtotal or 0.0) or total,
        discount_value=0.0,
        discount_type="percent",
        tax_rate_name=None,
        tax_rate_percent=0.0,
        tax_amount=abs(txn.tax_amount or 0.0),
        shipping_amount=0.0,
        total=total,
        balance_due=abs(txn.balance_due or 0.0),
        location_of_sale=txn.location,
        note_to_customer=txn.memo,
        memo_on_statement=None,
        lines=lines,
        created_at=txn.created_at,
        updated_at=txn.updated_at,
    )


@router.get("/{credit_memo_id}", response_model=CreditMemoResponse)
def get_credit_memo(
    credit_memo_id: int, db: Session = DbSession
) -> CreditMemoResponse:
    """Get a single credit memo by its primary key ID."""
    cm = (
        db.query(CreditMemo)
        .filter(CreditMemo.id == credit_memo_id, CreditMemo.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not cm:
        raise HTTPException(status_code=404, detail="Credit memo not found")
    return _cm_to_response(cm)


@router.patch("/{credit_memo_id}", response_model=CreditMemoResponse)
def update_credit_memo(
    credit_memo_id: int, body: CreditMemoUpdate, db: Session = DbSession
) -> CreditMemoResponse:
    """Update a credit memo and sync to transactions table."""
    cm = (
        db.query(CreditMemo)
        .filter(CreditMemo.id == credit_memo_id, CreditMemo.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not cm:
        raise HTTPException(status_code=404, detail="Credit memo not found")

    update_data = body.model_dump(exclude_unset=True)
    lines_data = update_data.pop("lines", None)

    for field, value in update_data.items():
        setattr(cm, field, value)
    db.flush()

    if lines_data is not None:
        for old_line in list(cm.lines):
            db.delete(old_line)
        db.flush()
        for line_payload in lines_data:
            line = CreditMemoLine(credit_memo_id=cm.id, **line_payload)
            db.add(line)
        db.flush()
        db.refresh(cm)

    _recompute_financials(cm)
    _validate_cm_payload(cm)
    db.flush()

    txn = _sync_transaction(db, cm)
    db.flush()
    sync_register_on_update(db, txn)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "credit_memo_number" in str(exc).lower() or "uq_credit_memos_company_cm_number" in str(exc).lower():
            raise HTTPException(
                status_code=409,
                detail="Duplicate credit memo number.",
            ) from None
        raise HTTPException(
            status_code=400,
            detail=f"Integrity error: {exc.orig}",
        ) from None
    db.refresh(cm)
    return _cm_to_response(cm)


@router.delete("/{credit_memo_id}", status_code=204)
def delete_credit_memo(
    credit_memo_id: int, db: Session = DbSession
) -> None:
    """Delete a credit memo and its linked transaction."""
    cm = (
        db.query(CreditMemo)
        .filter(CreditMemo.id == credit_memo_id, CreditMemo.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not cm:
        raise HTTPException(status_code=404, detail="Credit memo not found")

    if cm.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == cm.transaction_id).first()
        if txn:
            sync_register_on_delete(db, txn)
            # Break the two links to this mirror row before deleting it. The document's
            # own `transaction_id` is a real FOREIGN KEY and nothing told SQLAlchemy the
            # document depends on its mirror, so the pair was flushed in table order and
            # the parent went first — every seeded invoice (28/28) and sales receipt
            # (4/4) was undeletable, while a freshly created one happened to flush the
            # other way round, which is why no gate ever saw it. `source_txn_id` carries
            # no constraint and so was left DANGLING instead.
            cm.transaction_id = None
            unlink_source_references(db, txn.id)
            db.flush()
            db.delete(txn)

    db.delete(cm)
    db.commit()
