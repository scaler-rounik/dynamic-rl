"""SalesReceipt API routes — full CRUD with transaction sync."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.transactions import unlink_source_references
from app.services.register_sync import sync_register_on_create, sync_register_on_update, sync_register_on_delete
from app.models.account import Account
from app.models.payment_method import PaymentMethod
from app.models.sales_receipt import SalesReceipt, SalesReceiptLine
from app.models.transaction import Transaction, TransactionLine
from app.schemas.sales_receipt import (
    SalesReceiptCreate,
    SalesReceiptList,
    SalesReceiptResponse,
    SalesReceiptUpdate,
)

router = APIRouter(prefix="/sales-receipts", tags=["sales-receipts"])

DEFAULT_COMPANY_ID = 1


def _to_iso_date(date_str: str) -> str:
    """Convert MM/DD/YYYY to YYYY-MM-DD; return as-is if already ISO or unrecognised."""
    try:
        return datetime.strptime(date_str, "%m/%d/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return date_str


def _sync_transaction(db: Session, sr: SalesReceipt) -> Transaction:
    """Create or update the matching Transaction record."""
    if sr.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == sr.transaction_id).first()
        if txn:
            txn.txn_date = _to_iso_date(sr.receipt_date)
            txn.txn_number = sr.receipt_number
            txn.customer_id = sr.customer_id
            txn.subtotal = sr.subtotal
            txn.tax_amount = sr.tax_amount
            txn.total = sr.total
            txn.balance_due = sr.balance_due
            txn.status = sr.status
            txn.memo = sr.message_on_statement
            txn.delivery_method = sr.payment_method_name
            txn.account_id = sr.deposit_to_account_id
            for old_line in txn.lines:
                db.delete(old_line)
            db.flush()
            for line in sr.lines:
                db.add(TransactionLine(
                    transaction_id=txn.id,
                    line_number=line.line_number,
                    item_id=line.item_id,
                    description=line.description,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    amount=line.amount,
                    tax=line.tax,
                ))
            return txn

    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Sales Receipt",
        txn_number=sr.receipt_number,
        txn_date=_to_iso_date(sr.receipt_date),
        customer_id=sr.customer_id,
        subtotal=sr.subtotal,
        tax_amount=sr.tax_amount,
        total=sr.total,
        balance_due=sr.balance_due,
        status=sr.status,
        memo=sr.message_on_statement,
        delivery_method=sr.payment_method_name,
        account_id=sr.deposit_to_account_id,
    )
    db.add(txn)
    db.flush()

    for line in sr.lines:
        db.add(TransactionLine(
            transaction_id=txn.id,
            line_number=line.line_number,
            item_id=line.item_id,
            description=line.description,
            quantity=line.quantity,
            unit_price=line.unit_price,
            amount=line.amount,
            tax=line.tax,
        ))

    return txn


@router.post("", response_model=SalesReceiptResponse, status_code=201)
def create_sales_receipt(body: SalesReceiptCreate, db: Session = DbSession) -> SalesReceiptResponse:
    # Resolve payment method name
    pm_name = body.payment_method_name
    if body.payment_method_id and not pm_name:
        pm = db.query(PaymentMethod).filter(PaymentMethod.id == body.payment_method_id).first()
        if pm:
            pm_name = pm.name

    # Resolve deposit account name
    acc_name = body.deposit_to_account_name
    if body.deposit_to_account_id and not acc_name:
        acc = db.query(Account).filter(Account.id == body.deposit_to_account_id).first()
        if acc:
            acc_name = acc.name

    sr = SalesReceipt(
        company_id=DEFAULT_COMPANY_ID,
        customer_id=body.customer_id,
        customer_name=body.customer_name,
        customer_email=body.customer_email,
        send_later=body.send_later,
        bill_to=body.bill_to,
        receipt_number=body.receipt_number,
        receipt_date=body.receipt_date,
        location_of_sale=body.location_of_sale,
        status=body.status,
        payment_method_id=body.payment_method_id,
        payment_method_name=pm_name,
        deposit_to_account_id=body.deposit_to_account_id,
        deposit_to_account_name=acc_name,
        reference_no=body.reference_no,
        subtotal=body.subtotal,
        discount_value=body.discount_value,
        discount_type=body.discount_type,
        tax_rate_name=body.tax_rate_name,
        tax_rate_percent=body.tax_rate_percent,
        tax_amount=body.tax_amount,
        total=body.total,
        amount_received=body.amount_received,
        balance_due=body.balance_due,
        message_on_receipt=body.message_on_receipt,
        message_on_statement=body.message_on_statement,
    )
    db.add(sr)
    db.flush()

    if not sr.receipt_number:
        sr.receipt_number = str(1010 + sr.id)
        db.flush()

    for i, line in enumerate(body.lines):
        if line.item_id or line.description:
            db.add(SalesReceiptLine(
                sales_receipt_id=sr.id,
                line_number=line.line_number or i + 1,
                item_id=line.item_id,
                item_name=line.item_name,
                description=line.description,
                quantity=line.quantity,
                unit_price=line.unit_price,
                amount=line.amount,
                tax=line.tax,
            ))

    db.flush()
    txn = _sync_transaction(db, sr)
    sr.transaction_id = txn.id
    sync_register_on_create(db, txn)
    db.commit()
    db.refresh(sr)
    return SalesReceiptResponse.model_validate(sr)


@router.get("", response_model=SalesReceiptList)
def list_sales_receipts(db: Session = DbSession) -> SalesReceiptList:
    receipts = (
        db.query(SalesReceipt)
        .filter(SalesReceipt.company_id == DEFAULT_COMPANY_ID)
        .order_by(SalesReceipt.id.desc())
        .all()
    )
    return SalesReceiptList(
        sales_receipts=[SalesReceiptResponse.model_validate(r) for r in receipts],
        total=len(receipts),
    )


@router.get("/by-transaction/{transaction_id}", response_model=SalesReceiptResponse)
def get_sales_receipt_by_transaction(transaction_id: int, db: Session = DbSession) -> SalesReceiptResponse:
    """Get a single sales receipt by its linked transaction_id."""
    sr = db.query(SalesReceipt).filter(
        SalesReceipt.transaction_id == transaction_id,
        SalesReceipt.company_id == DEFAULT_COMPANY_ID,
    ).first()
    if not sr:
        raise HTTPException(status_code=404, detail="Sales receipt not found")
    return SalesReceiptResponse.model_validate(sr)


@router.get("/{receipt_id}", response_model=SalesReceiptResponse)
def get_sales_receipt(receipt_id: int, db: Session = DbSession) -> SalesReceiptResponse:
    """Get a single sales receipt by ID."""
    sr = db.query(SalesReceipt).filter(
        SalesReceipt.id == receipt_id,
        SalesReceipt.company_id == DEFAULT_COMPANY_ID,
    ).first()
    if not sr:
        raise HTTPException(status_code=404, detail="Sales receipt not found")
    return SalesReceiptResponse.model_validate(sr)


@router.patch("/{receipt_id}", response_model=SalesReceiptResponse)
def update_sales_receipt(receipt_id: int, body: SalesReceiptUpdate, db: Session = DbSession) -> SalesReceiptResponse:
    sr = db.query(SalesReceipt).filter(
        SalesReceipt.id == receipt_id,
        SalesReceipt.company_id == DEFAULT_COMPANY_ID,
    ).first()
    if not sr:
        raise HTTPException(status_code=404, detail="Sales receipt not found")

    for field, val in body.model_dump(exclude_unset=True, exclude={"lines"}).items():
        setattr(sr, field, val)

    if not sr.receipt_number:
        sr.receipt_number = str(1010 + sr.id)

    if body.lines is not None:
        for old in sr.lines:
            db.delete(old)
        db.flush()
        for i, line in enumerate(body.lines):
            if line.item_id or line.description:
                db.add(SalesReceiptLine(
                    sales_receipt_id=sr.id,
                    line_number=line.line_number or i + 1,
                    item_id=line.item_id,
                    item_name=line.item_name,
                    description=line.description,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    amount=line.amount,
                    tax=line.tax,
                ))

    db.flush()
    txn = _sync_transaction(db, sr)
    sync_register_on_update(db, txn)
    db.commit()
    db.refresh(sr)
    return SalesReceiptResponse.model_validate(sr)


@router.delete("/{receipt_id}", status_code=204)
def delete_sales_receipt(receipt_id: int, db: Session = DbSession) -> None:
    sr = db.query(SalesReceipt).filter(
        SalesReceipt.id == receipt_id,
        SalesReceipt.company_id == DEFAULT_COMPANY_ID,
    ).first()
    if not sr:
        raise HTTPException(status_code=404, detail="Sales receipt not found")

    if sr.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == sr.transaction_id).first()
        if txn:
            sync_register_on_delete(db, txn)
            # Break the two links to this mirror row before deleting it. The document's
            # own `transaction_id` is a real FOREIGN KEY and nothing told SQLAlchemy the
            # document depends on its mirror, so the pair was flushed in table order and
            # the parent went first — every seeded invoice (28/28) and sales receipt
            # (4/4) was undeletable, while a freshly created one happened to flush the
            # other way round, which is why no gate ever saw it. `source_txn_id` carries
            # no constraint and so was left DANGLING instead.
            sr.transaction_id = None
            unlink_source_references(db, txn.id)
            db.flush()
            db.delete(txn)

    db.delete(sr)
    db.commit()
