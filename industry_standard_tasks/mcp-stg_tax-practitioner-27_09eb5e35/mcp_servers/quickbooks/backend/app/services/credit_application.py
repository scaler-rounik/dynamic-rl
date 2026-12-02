"""
Credit Application Service.

Auto-applies available credit memos to invoices (and vice versa)
when either is created or updated, following QuickBooks business logic.
Also creates auto-Payment transactions to record the linkage.
"""

from datetime import date

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.credit_memo import CreditMemo
from app.models.invoice import Invoice
from app.models.transaction import Transaction, TransactionLine
from app.services.register_sync import sync_register_on_create

DEFAULT_COMPANY_ID = 1
AUTO_PAYMENT_MEMO = "Created by QB Online to link credits to charges."


def _get_ar_account(db: Session) -> Account | None:
    """Return Accounts Receivable account for the default company."""
    return (
        db.query(Account)
        .filter(
            Account.company_id == DEFAULT_COMPANY_ID,
            Account.account_type == "Accounts receivable (A/R)",
        )
        .first()
    )


def _create_auto_payment(
    db: Session,
    customer_id: int,
    amount: float,
    payment_date: str,
    invoice_txn_id: int | None,
    cm_txn_id: int | None = None,
) -> Transaction:
    """Create an auto-Payment transaction to record a credit-to-invoice application."""
    ar_account = _get_ar_account(db)

    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Payment",
        txn_date=payment_date,
        customer_id=customer_id,
        total=amount,
        balance_due=0.0,
        status="Closed",
        memo=AUTO_PAYMENT_MEMO,
        account_id=ar_account.id if ar_account else None,
        # Do NOT set source_txn_id — auto-payments are linked via TransactionLine
        # markers (credit_application / credit_source), not source_txn_id.
        # Setting source_txn_id would make them appear in /receive-payments/by-source-txn
        # and be treated as editable manual payments.
    )
    db.add(txn)
    db.flush()

    line_num = 1
    if invoice_txn_id:
        db.add(TransactionLine(
            transaction_id=txn.id,
            line_number=line_num,
            description=f"credit_application:{invoice_txn_id}",
            amount=amount,
        ))
        line_num += 1

    if cm_txn_id:
        db.add(TransactionLine(
            transaction_id=txn.id,
            line_number=line_num,
            description=f"credit_source:{cm_txn_id}",
            amount=amount,
        ))

    sync_register_on_create(db, txn)
    return txn


def _sync_invoice_transaction(db: Session, inv: Invoice) -> None:
    """Update the linked Transaction record for an invoice after credit application."""
    if not inv.transaction_id:
        return
    txn = db.query(Transaction).filter(Transaction.id == inv.transaction_id).first()
    if txn:
        txn.balance_due = inv.balance_due
        txn.status = inv.status


def _sync_cm_transaction(db: Session, cm: CreditMemo) -> None:
    """Update the linked Transaction record for a credit memo after application."""
    if not cm.transaction_id:
        return
    txn = db.query(Transaction).filter(Transaction.id == cm.transaction_id).first()
    if txn:
        txn.balance_due = float(cm.balance_due)
        txn.status = cm.status


def _update_cm_status(cm: CreditMemo) -> None:
    """Set credit memo status based on balance_due vs total."""
    if float(cm.balance_due) <= 0:
        cm.status = "Applied"
    elif float(cm.balance_due) < float(cm.total):
        cm.status = "Partially applied"
    else:
        cm.status = "Unapplied"


def _update_invoice_status(inv: Invoice) -> None:
    """Set invoice status based on balance_due. Only changes to Paid if fully paid."""
    if inv.balance_due <= 0:
        inv.status = "Paid"
        inv.balance_due = 0.0
    elif inv.balance_due < inv.total:
        # Keep existing status text (e.g. "Due in 3 days") but the partial payment
        # is reflected by balance_due < total. The display layer handles "Partially paid".
        pass


def apply_credits_to_invoice(db: Session, inv: Invoice) -> int:
    """Apply available credit memos to a newly created/updated invoice.

    Returns number of credits applied.
    """
    if not inv.customer_id or inv.balance_due <= 0:
        return 0

    # Find unapplied/partially-applied credit memos for this customer, oldest first.
    # Lock rows to prevent concurrent allocations from double-applying credits.
    credit_memos = (
        db.query(CreditMemo)
        .filter(
            CreditMemo.company_id == DEFAULT_COMPANY_ID,
            CreditMemo.customer_id == inv.customer_id,
            CreditMemo.balance_due > 0,
            CreditMemo.status.notin_(["Voided", "Applied"]),
        )
        .order_by(CreditMemo.credit_memo_date.asc(), CreditMemo.id.asc())
        .with_for_update()
        .all()
    )

    if not credit_memos:
        return 0

    applied_count = 0
    today_str = date.today().isoformat()

    for cm in credit_memos:
        if inv.balance_due <= 0:
            break

        apply_amount = round(min(float(cm.balance_due), inv.balance_due), 2)
        if apply_amount <= 0:
            continue

        # Reduce balances
        cm.balance_due = round(float(cm.balance_due) - apply_amount, 2)
        inv.balance_due = round(inv.balance_due - apply_amount, 2)

        # Update statuses
        _update_cm_status(cm)
        _update_invoice_status(inv)

        # Sync linked transactions
        _sync_cm_transaction(db, cm)
        _sync_invoice_transaction(db, inv)

        # Create auto-payment transaction
        _create_auto_payment(
            db,
            customer_id=inv.customer_id,
            amount=apply_amount,
            payment_date=today_str,
            invoice_txn_id=inv.transaction_id,
            cm_txn_id=cm.transaction_id,
        )

        applied_count += 1

    return applied_count


def apply_selected_credits_to_invoices(
    db: Session,
    credit_applications: list[dict],
    invoice_ids: list[int],
    payment_txn: Transaction,
) -> float:
    """Apply user-selected credit memos to invoices in a Receive Payment flow.

    Uses row-locking and shared status/transaction sync helpers.

    Args:
        credit_applications: list of {"credit_memo_id": int, "amount": float}
        invoice_ids: ordered list of invoice IDs that received payments
        payment_txn: the Payment Transaction record (for creating TransactionLine markers)

    Returns:
        Total credit amount applied.
    """
    if not credit_applications:
        return 0.0

    cm_ids = [ca["credit_memo_id"] for ca in credit_applications]
    # Lock credit memo rows to prevent concurrent double-application
    credit_memos = (
        db.query(CreditMemo)
        .filter(
            CreditMemo.company_id == DEFAULT_COMPANY_ID,
            CreditMemo.id.in_(cm_ids),
            CreditMemo.balance_due > 0,
        )
        .with_for_update()
        .all()
    )
    cm_map = {cm.id: cm for cm in credit_memos}

    # Load target invoices (locked)
    invoices = (
        db.query(Invoice)
        .filter(
            Invoice.company_id == DEFAULT_COMPANY_ID,
            Invoice.id.in_(invoice_ids),
        )
        .with_for_update()
        .all()
    ) if invoice_ids else []
    inv_map = {inv.id: inv for inv in invoices}

    credit_total = 0.0
    line_num = 100  # start high to avoid conflict with invoice_payment lines

    for ca in credit_applications:
        cm = cm_map.get(ca["credit_memo_id"])
        if not cm or ca["amount"] <= 0:
            continue

        # Cap by the credit memo's available balance
        budget = round(min(ca["amount"], float(cm.balance_due)), 2)
        if budget <= 0:
            continue

        # Apply credit to invoices first — track what was actually used
        actually_applied = 0.0
        remaining = budget
        for inv_id in invoice_ids:
            if remaining <= 0:
                break
            inv = inv_map.get(inv_id)
            if not inv or inv.balance_due <= 0:
                continue
            reduce = round(min(remaining, inv.balance_due), 2)
            inv.balance_due = round(inv.balance_due - reduce, 2)
            _update_invoice_status(inv)
            _sync_invoice_transaction(db, inv)
            if inv.transaction_id is not None:
                db.add(TransactionLine(
                    transaction_id=payment_txn.id,
                    line_number=line_num,
                    description=f"credit_application:{inv.transaction_id}",
                    amount=reduce,
                ))
                line_num += 1
            remaining -= reduce
            actually_applied += reduce

        if actually_applied <= 0:
            continue

        # Only deduct what was actually applied to invoices from the credit memo
        cm.balance_due = round(float(cm.balance_due) - actually_applied, 2)
        _update_cm_status(cm)
        _sync_cm_transaction(db, cm)

        # Record credit_source marker on the payment transaction
        if cm.transaction_id is not None:
            db.add(TransactionLine(
                transaction_id=payment_txn.id,
                line_number=line_num,
                description=f"credit_source:{cm.transaction_id}",
                amount=actually_applied,
            ))
            line_num += 1

        credit_total += actually_applied

    db.flush()
    return credit_total


def apply_credit_memo_to_invoices(db: Session, cm: CreditMemo) -> int:
    """Apply a newly created credit memo to outstanding invoices for the customer.

    Returns number of invoices applied to.
    """
    if not cm.customer_id or float(cm.balance_due) <= 0:
        return 0

    # Find outstanding invoices for this customer, oldest due first.
    # Lock rows to prevent concurrent allocations from double-applying credits.
    invoices = (
        db.query(Invoice)
        .filter(
            Invoice.company_id == DEFAULT_COMPANY_ID,
            Invoice.customer_id == cm.customer_id,
            Invoice.balance_due > 0,
            Invoice.status.notin_(["Paid", "Voided", "Closed"]),
        )
        .order_by(Invoice.due_date.asc(), Invoice.id.asc())
        .with_for_update()
        .all()
    )

    if not invoices:
        return 0

    applied_count = 0
    today_str = date.today().isoformat()

    for inv in invoices:
        if float(cm.balance_due) <= 0:
            break

        apply_amount = round(min(float(cm.balance_due), inv.balance_due), 2)
        if apply_amount <= 0:
            continue

        # Reduce balances
        cm.balance_due = round(float(cm.balance_due) - apply_amount, 2)
        inv.balance_due = round(inv.balance_due - apply_amount, 2)

        # Update statuses
        _update_cm_status(cm)
        _update_invoice_status(inv)

        # Sync linked transactions
        _sync_cm_transaction(db, cm)
        _sync_invoice_transaction(db, inv)

        # Create auto-payment transaction
        _create_auto_payment(
            db,
            customer_id=cm.customer_id,
            amount=apply_amount,
            payment_date=today_str,
            invoice_txn_id=inv.transaction_id,
            cm_txn_id=cm.transaction_id,
        )

        applied_count += 1

    return applied_count
