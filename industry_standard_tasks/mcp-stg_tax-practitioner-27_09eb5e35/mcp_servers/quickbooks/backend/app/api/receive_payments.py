"""Receive Payment API — records a customer payment and applies it to invoices."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.services.register_sync import sync_register_on_create, sync_register_on_update
from app.models.account import Account
from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.payment_method import PaymentMethod
from app.models.transaction import Transaction, TransactionLine
from app.schemas.receive_payment import (
    CreditApplicationDetail,
    ReceivePaymentCreate,
    ReceivePaymentResponse,
    InvoicePaymentItem,
    InvoicePaymentDetail,
)

router = APIRouter(prefix="/receive-payments", tags=["receive-payments"])

DEFAULT_COMPANY_ID = 1


def _normalize_date(date_str: str) -> str:
    """Convert MM/DD/YYYY to YYYY-MM-DD if needed."""
    if "/" in date_str:
        parts = date_str.split("/")
        if len(parts) == 3:
            return f"{parts[2]}-{parts[0].zfill(2)}-{parts[1].zfill(2)}"
    return date_str


def _format_date_for_frontend(date_str: str) -> str:
    """Convert YYYY-MM-DD to MM/DD/YYYY for frontend."""
    if "-" in date_str and "/" not in date_str:
        parts = date_str.split("-")
        if len(parts) == 3:
            return f"{parts[1]}/{parts[2]}/{parts[0]}"
    return date_str


def _save_invoice_payment_lines(
    db: Session, txn_id: int, payments: list[InvoicePaymentItem]
) -> None:
    """Persist invoice payment allocations as TransactionLine records."""
    # Remove old lines first
    db.query(TransactionLine).filter(TransactionLine.transaction_id == txn_id).delete()
    db.flush()
    for i, p in enumerate(payments):
        db.add(TransactionLine(
            transaction_id=txn_id,
            line_number=i + 1,
            description=f"invoice_payment:{p.invoice_id}",
            amount=p.amount,
        ))


def _load_invoice_payment_lines(db: Session, txn_id: int) -> list[InvoicePaymentDetail]:
    """Read back invoice payment allocations from TransactionLine records with full invoice details."""
    lines = (
        db.query(TransactionLine)
        .filter(TransactionLine.transaction_id == txn_id)
        .order_by(TransactionLine.line_number)
        .all()
    )
    result: list[InvoicePaymentDetail] = []
    for line in lines:
        if not line.description:
            continue

        kind: str | None = None
        parsed_id: int | None = None

        if line.description.startswith("invoice_payment:"):
            kind = "invoice_payment"
            parsed_id = int(line.description.split(":")[1])
        elif line.description.startswith("credit_application:"):
            kind = "credit_application"
            parsed_id = int(line.description.split(":")[1])
        else:
            continue

        payment_amount = line.amount or 0.0
        invoice: Invoice | None = None

        if kind == "invoice_payment":
            # parsed_id is an Invoice table ID — look up directly
            invoice = db.query(Invoice).filter(Invoice.id == parsed_id).first()
        elif kind == "credit_application":
            # parsed_id is a Transaction ID — resolve to Invoice via transaction_id FK
            invoice = (
                db.query(Invoice)
                .filter(Invoice.transaction_id == parsed_id)
                .first()
            )

        if invoice:
            detail = InvoicePaymentDetail(
                invoice_id=invoice.id,
                amount=payment_amount,
                invoice_number=invoice.invoice_number,
                invoice_date=_format_date_for_frontend(invoice.invoice_date) if invoice.invoice_date else None,
                due_date=_format_date_for_frontend(invoice.due_date) if invoice.due_date else None,
                original_amount=invoice.total,
                open_balance=round((invoice.balance_due or 0.0) + payment_amount, 2),
            )
        else:
            # Fallback: try the transactions table directly
            inv_txn = (
                db.query(Transaction)
                .filter(Transaction.id == parsed_id, Transaction.txn_type == "Invoice")
                .first()
            )
            fallback_inv_id = parsed_id
            if inv_txn:
                # If the Transaction has a linked Invoice, prefer its ID
                linked = db.query(Invoice).filter(Invoice.transaction_id == inv_txn.id).first()
                if linked:
                    fallback_inv_id = linked.id
                detail = InvoicePaymentDetail(
                    invoice_id=fallback_inv_id,
                    amount=payment_amount,
                    invoice_number=inv_txn.txn_number,
                    invoice_date=_format_date_for_frontend(inv_txn.txn_date) if inv_txn.txn_date else None,
                    due_date=_format_date_for_frontend(inv_txn.due_date) if inv_txn.due_date else None,
                    original_amount=inv_txn.total,
                    open_balance=round((inv_txn.balance_due or 0.0) + payment_amount, 2),
                )
            else:
                detail = InvoicePaymentDetail(invoice_id=fallback_inv_id, amount=payment_amount)

        result.append(detail)
    return result


def _load_credit_applications(db: Session, txn_id: int) -> list[CreditApplicationDetail]:
    """Load credit memo applications from TransactionLine markers for a payment."""
    from app.models.credit_memo import CreditMemo
    lines = (
        db.query(TransactionLine)
        .filter(
            TransactionLine.transaction_id == txn_id,
            TransactionLine.description.like("credit_source:%"),
        )
        .all()
    )
    result: list[CreditApplicationDetail] = []
    for line in lines:
        cm_txn_id = int(line.description.split(":")[1])
        amount = line.amount or 0.0
        # Find the CreditMemo by its transaction_id
        cm = db.query(CreditMemo).filter(CreditMemo.transaction_id == cm_txn_id).first()
        if cm:
            result.append(CreditApplicationDetail(
                credit_memo_id=cm.id,
                credit_memo_txn_id=cm_txn_id,
                amount=amount,
            ))
        else:
            # Fallback: use txn_id as credit_memo_id
            result.append(CreditApplicationDetail(
                credit_memo_id=cm_txn_id,
                credit_memo_txn_id=cm_txn_id,
                amount=amount,
            ))
    return result


def _apply_invoice_payments(
    db: Session,
    payload: ReceivePaymentCreate,
) -> list[InvoicePaymentItem]:
    """Apply payment amounts to invoices, return applied payments."""
    applied_payments: list[InvoicePaymentItem] = []
    remaining_budget = round(payload.amount_received, 2)

    for item in payload.invoice_payments:
        if item.amount <= 0 or remaining_budget <= 0:
            continue

        # Try invoices table first
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == item.invoice_id, Invoice.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
        if invoice:
            capped_amount = min(item.amount, invoice.balance_due or 0.0, remaining_budget)
            capped_amount = round(capped_amount, 2)
            if capped_amount <= 0:
                continue

            new_balance = max(0.0, round(invoice.balance_due - capped_amount, 2))
            invoice.balance_due = new_balance
            invoice.status = "Paid" if new_balance == 0 else "Partial"

            if payload.deposit_to_account_id:
                invoice.deposit_to_account_id = payload.deposit_to_account_id
            if payload.reference_no:
                invoice.deposit_reference_no = payload.reference_no

            # Sync linked Transaction if present
            if invoice.transaction_id:
                linked_txn = (
                    db.query(Transaction)
                    .filter(Transaction.id == invoice.transaction_id)
                    .first()
                )
                if linked_txn:
                    linked_txn.balance_due = new_balance
                    linked_txn.status = invoice.status

            applied_payments.append(InvoicePaymentItem(invoice_id=item.invoice_id, amount=capped_amount))
            remaining_budget = round(remaining_budget - capped_amount, 2)
            continue

        # Fall back to transactions table
        inv_txn = (
            db.query(Transaction)
            .filter(
                Transaction.id == item.invoice_id,
                Transaction.txn_type == "Invoice",
                Transaction.company_id == DEFAULT_COMPANY_ID,
            )
            .first()
        )
        if not inv_txn:
            continue

        capped_amount = min(item.amount, inv_txn.balance_due or 0.0, remaining_budget)
        capped_amount = round(capped_amount, 2)
        if capped_amount <= 0:
            continue

        new_balance = max(0.0, round((inv_txn.balance_due or 0.0) - capped_amount, 2))
        inv_txn.balance_due = new_balance
        inv_txn.status = "Paid" if new_balance == 0 else "Partial"

        applied_payments.append(InvoicePaymentItem(invoice_id=item.invoice_id, amount=capped_amount))
        remaining_budget = round(remaining_budget - capped_amount, 2)

    return applied_payments


@router.get("/by-source-txn/{txn_id}", response_model=ReceivePaymentResponse)
def get_payment_by_source_txn(
    txn_id: int,
    db: Session = DbSession,
) -> ReceivePaymentResponse:
    """Fetch existing payment by source invoice transaction ID or by its own ID."""
    # First try: lookup by source_txn_id (coming from invoice page)
    txn = (
        db.query(Transaction)
        .filter(
            Transaction.source_txn_id == txn_id,
            Transaction.txn_type == "Payment",
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .order_by(Transaction.id.desc())
        .first()
    )
    # Fallback: lookup by the payment's own transaction ID (coming from transactions table)
    if not txn:
        txn = (
            db.query(Transaction)
            .filter(
                Transaction.id == txn_id,
                Transaction.txn_type == "Payment",
                Transaction.company_id == DEFAULT_COMPANY_ID,
            )
            .first()
        )
    if not txn:
        raise HTTPException(status_code=404, detail="Payment not found")

    return ReceivePaymentResponse(
        id=txn.id,
        customer_id=txn.customer_id,
        payment_date=_format_date_for_frontend(txn.txn_date),
        payment_method_id=txn.payment_method_id,
        deposit_to_account_id=txn.account_id,
        reference_no=txn.reference_no,
        amount_received=txn.total or 0.0,
        memo=txn.memo,
        status=txn.status,
        invoice_payments=_load_invoice_payment_lines(db, txn.id),
        credit_applications=_load_credit_applications(db, txn.id),
    )


@router.post("", response_model=ReceivePaymentResponse)
def create_receive_payment(
    payload: ReceivePaymentCreate,
    db: Session = DbSession,
) -> ReceivePaymentResponse:
    """Record a payment received from a customer and apply it to invoices."""

    payment_date = _normalize_date(payload.payment_date)

    # Validate customer if provided
    customer = None
    if payload.customer_id:
        customer = (
            db.query(Customer)
            .filter(Customer.id == payload.customer_id, Customer.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")

    # Resolve payment method name for display
    pm_display: str | None = None
    if payload.payment_method_id:
        pm = db.query(PaymentMethod).filter(PaymentMethod.id == payload.payment_method_id).first()
        if pm:
            pm_display = pm.name

    # Create the payment transaction
    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Payment",
        txn_date=payment_date,
        customer_id=payload.customer_id,
        account_id=payload.deposit_to_account_id,
        total=payload.amount_received,
        balance_due=0.0,
        status="Paid",
        memo=payload.memo,
        payment_method_id=payload.payment_method_id,
        txn_number=payload.reference_no,
        reference_no=payload.reference_no,
        source_txn_id=payload.source_txn_id,
        delivery_method=pm_display,
    )
    db.add(txn)
    db.flush()

    applied_payments = _apply_invoice_payments(db, payload)
    _save_invoice_payment_lines(db, txn.id, applied_payments)

    # Apply credit memos via shared service (row-locking, status/txn sync)
    from app.services.credit_application import apply_selected_credits_to_invoices
    credit_total = apply_selected_credits_to_invoices(
        db,
        credit_applications=[{"credit_memo_id": ca.credit_memo_id, "amount": ca.amount} for ca in payload.credit_applications],
        invoice_ids=[ip.invoice_id for ip in applied_payments],
        payment_txn=txn,
    )

    # Update customer balance
    if customer:
        total_paid = sum(p.amount for p in applied_payments) + credit_total
        customer.balance = max(0.0, round((customer.balance or 0.0) - total_paid, 2))

    _post_against_receivables(db, txn)
    sync_register_on_create(db, txn)
    db.commit()

    return ReceivePaymentResponse(
        id=txn.id,
        customer_id=payload.customer_id,
        payment_date=payload.payment_date,
        payment_method_id=payload.payment_method_id,
        deposit_to_account_id=payload.deposit_to_account_id,
        reference_no=payload.reference_no,
        amount_received=payload.amount_received,
        memo=payload.memo,
        status=txn.status,
        invoice_payments=_load_invoice_payment_lines(db, txn.id),
    )


def _reopened_status(balance_due: float, owed: float) -> str:
    if balance_due <= 0:
        return "Paid"
    return "Partial" if balance_due < owed else "Open"


def _post_against_receivables(db: Session, txn: Transaction) -> None:
    """Name A/R as the payment's other side, so the register posts both of them.

    Without it the row names its own deposit account and never reduces the
    receivable. A category already on the payment is kept.
    """
    if txn.category:
        return
    ar_account = (
        db.query(Account)
        .filter(Account.company_id == DEFAULT_COMPANY_ID, Account.account_type == "Accounts receivable (A/R)")
        .order_by(Account.id)
        .first()
    )
    if ar_account and ar_account.id != txn.account_id:
        txn.category = ar_account.display_name or ar_account.name


def _reverse_invoice_allocations(db: Session, payment_txn_id: int) -> bool:
    """Give back each invoice what this payment's ``invoice_payment:<id>`` lines took off it."""
    allocations = (
        db.query(TransactionLine)
        .filter(
            TransactionLine.transaction_id == payment_txn_id,
            TransactionLine.description.like("invoice_payment:%"),
        )
        .all()
    )
    for line in allocations:
        invoice_id = int((line.description or "").split(":")[1])
        # Same resolution order as `_apply_invoice_payments`: an invoice record, else a
        # transaction-only invoice carrying its own balance.
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == invoice_id, Invoice.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
        if invoice:
            owed = round((invoice.total or 0.0) - (invoice.deposit_amount or 0.0), 2)
            invoice.balance_due = min(round((invoice.balance_due or 0.0) + (line.amount or 0.0), 2), owed)
            invoice.status = _reopened_status(invoice.balance_due, owed)
            if invoice.transaction_id:
                linked = db.query(Transaction).filter(Transaction.id == invoice.transaction_id).first()
                if linked:
                    linked.balance_due = invoice.balance_due
                    linked.status = invoice.status
            continue
        inv_txn = (
            db.query(Transaction)
            .filter(
                Transaction.id == invoice_id,
                Transaction.txn_type == "Invoice",
                Transaction.company_id == DEFAULT_COMPANY_ID,
            )
            .first()
        )
        if inv_txn:
            owed = round(inv_txn.total or 0.0, 2)
            inv_txn.balance_due = min(round((inv_txn.balance_due or 0.0) + (line.amount or 0.0), 2), owed)
            inv_txn.status = _reopened_status(inv_txn.balance_due, owed)
    db.flush()
    return bool(allocations)


@router.put("/{payment_id}", response_model=ReceivePaymentResponse)
def update_receive_payment(
    payment_id: int,
    payload: ReceivePaymentCreate,
    db: Session = DbSession,
) -> ReceivePaymentResponse:
    """Update an existing payment transaction."""
    txn = (
        db.query(Transaction)
        .filter(
            Transaction.id == payment_id,
            Transaction.txn_type == "Payment",
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Payment not found")

    old_total = round(txn.total or 0.0, 2)
    old_customer_id = txn.customer_id

    # --- 1. Reverse what this payment applied ---
    # Its allocation lines record every invoice it paid and how much; only a legacy
    # payment without them falls back to the single invoice it was raised from.
    reversed_from_lines = _reverse_invoice_allocations(db, txn.id)
    if txn.source_txn_id and not reversed_from_lines:
        old_invoice = (
            db.query(Invoice)
            .filter(Invoice.id == txn.source_txn_id, Invoice.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
        if old_invoice:
            old_invoice.balance_due = round((old_invoice.balance_due or 0.0) + old_total, 2)
            old_invoice.status = "Open" if old_invoice.balance_due > 0 else "Paid"
            if old_invoice.transaction_id:
                linked = db.query(Transaction).filter(Transaction.id == old_invoice.transaction_id).first()
                if linked:
                    linked.balance_due = old_invoice.balance_due
                    linked.status = old_invoice.status
        else:
            old_inv_txn = (
                db.query(Transaction)
                .filter(
                    Transaction.id == txn.source_txn_id,
                    Transaction.txn_type == "Invoice",
                    Transaction.company_id == DEFAULT_COMPANY_ID,
                )
                .first()
            )
            if old_inv_txn:
                old_inv_txn.balance_due = round((old_inv_txn.balance_due or 0.0) + old_total, 2)
                old_inv_txn.status = "Open" if old_inv_txn.balance_due > 0 else "Paid"

    # Reverse old customer balance
    if old_customer_id:
        old_customer = (
            db.query(Customer)
            .filter(Customer.id == old_customer_id, Customer.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
        if old_customer:
            old_customer.balance = round((old_customer.balance or 0.0) + old_total, 2)

    # --- 2. Update the payment transaction header ---
    payment_date = _normalize_date(payload.payment_date)
    txn.txn_date = payment_date
    txn.customer_id = payload.customer_id
    txn.account_id = payload.deposit_to_account_id
    txn.total = payload.amount_received
    txn.memo = payload.memo
    txn.payment_method_id = payload.payment_method_id
    txn.txn_number = payload.reference_no
    txn.reference_no = payload.reference_no

    # --- 3. Apply new invoice payments ---
    applied_payments = _apply_invoice_payments(db, payload)
    _save_invoice_payment_lines(db, txn.id, applied_payments)

    # --- 3.5. Apply credit memos via shared service ---
    from app.services.credit_application import apply_selected_credits_to_invoices
    credit_total = apply_selected_credits_to_invoices(
        db,
        credit_applications=[{"credit_memo_id": ca.credit_memo_id, "amount": ca.amount} for ca in payload.credit_applications],
        invoice_ids=[ip.invoice_id for ip in applied_payments],
        payment_txn=txn,
    )

    # --- 4. Update new customer balance ---
    if payload.customer_id:
        new_customer = (
            db.query(Customer)
            .filter(Customer.id == payload.customer_id, Customer.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
        if new_customer:
            total_paid = sum(p.amount for p in applied_payments) + credit_total
            new_customer.balance = max(0.0, round((new_customer.balance or 0.0) - total_paid, 2))

    _post_against_receivables(db, txn)
    sync_register_on_update(db, txn)
    db.commit()

    return ReceivePaymentResponse(
        id=txn.id,
        customer_id=payload.customer_id,
        payment_date=payload.payment_date,
        payment_method_id=payload.payment_method_id,
        deposit_to_account_id=payload.deposit_to_account_id,
        reference_no=payload.reference_no,
        amount_received=payload.amount_received,
        memo=payload.memo,
        status=txn.status,
        invoice_payments=_load_invoice_payment_lines(db, txn.id),
        credit_applications=_load_credit_applications(db, txn.id),
    )
