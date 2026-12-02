"""
Register sync service.

Keeps RegisterTransaction entries and Account.balance in sync
whenever a Transaction is created, updated, or deleted.
"""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction, TransactionLine
from app.services.double_entry import (
    CREDIT_REGISTER_TYPES_WITH_EQUITY,
    ContraIndex,
    register_columns,
    rows_for_transaction,
    sync_contra_row,
)

# Transaction types where money goes OUT of the account (payment)
PAYMENT_TXN_TYPES = {
    "Expense",
    "Cash Expense",
    "Cash Purchase",
    "Credit Card Expense",
    "Credit Card Credit",
    "Check",
    "Bill",
    "Bill Payment",
    "Bill Payment (Check)",
    "Bill Payment (Credit Card)",
    "Purchase Order",
    "Vendor Credit",
    "Credit Card Payment",
    "CC-Credit",
    "Transfer",
    "Refund",
    "Refund Receipt",
    # A credit memo reduces what the customer owes, so it leaves A/R like a payment.
    "Credit Memo",
}

#: Types that *originate* a liability rather than settle one. Entered on the
#: liability's own register they increase it, so they belong in `deposit`, not
#: `payment` — which is how the seed stores every Bill and Credit Card Charge,
#: and the only reading `profit_and_loss.CREDIT_REGISTER_TYPES` agrees with.
#: Settlements (Bill Payment, Credit Card Payment) still reduce the liability
#: and stay in `payment`.
LIABILITY_ORIGINATING_TYPES = {
    "Bill",
    "Credit Card Expense",
    "Credit Card Charge",
}

# Transaction types where money comes IN to the account (deposit)
DEPOSIT_TXN_TYPES = {
    "Invoice",
    "Sales Receipt",
    "Payment",
    "Deposit",
}


#: How a multi-account distribution is labelled in the register.
SPLIT_ACCOUNT_NAME = "-Split-"

#: The one type that carries its accounts on its lines instead of its header.
JOURNAL_TXN_TYPE = "Journal"


def _distribution_account_name(txn: Transaction, account: Account | None) -> str | None:
    """
    The register row's *distribution* account — the other side of the entry.

    A register row is one-sided (and so unbalanced in the ledger reports) when
    its `account_name` repeats the account the register itself is on. The
    category carries the real contra account, so prefer it and fall back to the
    register's own account only when there is nothing better.
    """
    category = (txn.category or "").strip()
    own_name = (account.display_name or account.name) if account else None
    if not category or category == own_name:
        return own_name
    # The seed data spells the split marker "-Split-"; categories use "--Split--".
    if category.strip("-").lower() == "split":
        return SPLIT_ACCOUNT_NAME
    return category


def _get_payee(txn: Transaction) -> str | None:
    """Resolve payee display name from transaction relationships."""
    if txn.payee_name:
        return txn.payee_name
    if txn.customer and txn.customer.display_name:
        return txn.customer.display_name
    if txn.vendor and txn.vendor.display_name:
        return txn.vendor.display_name
    return None


def _get_payment_deposit(
    txn_type: str, total: float, account_type: str = ""
) -> tuple[float | None, float | None]:
    """Determine payment vs deposit amounts based on transaction type.

    The register the row sits on matters: on a bank account a bill is money
    going out, but a bill entered on Accounts Payable is the payable being
    *created*, which is a balance increase. Getting that backwards flips the
    sign the P&L reads off the row.
    """
    if (
        txn_type in LIABILITY_ORIGINATING_TYPES
        and account_type in CREDIT_REGISTER_TYPES_WITH_EQUITY
    ):
        return (None, abs(total))
    if txn_type in PAYMENT_TXN_TYPES:
        return (abs(total), None)
    if txn_type in DEPOSIT_TXN_TYPES:
        return (None, abs(total))
    # Default: treat positive as deposit, negative as payment
    if total >= 0:
        return (None, abs(total))
    return (abs(total), None)


def _primary_register_row(db: Session, txn: Transaction) -> RegisterTransaction | None:
    """The row on the transaction's *own* register, not its contra side.

    A posting transaction holds two rows — the register it was entered on and
    the account it posts against. Only the first mirrors the transaction, so it
    is the one every sync path edits; the contra is then re-derived from it.
    """
    rows = rows_for_transaction(db, txn.id)
    if not rows:
        return None
    for row in rows:
        if row.account_id == txn.account_id:
            return row
    return rows[0]


def _post_journal_lines(db: Session, txn: Transaction) -> RegisterTransaction | None:
    """Post a line-driven journal: one register row per line that names an account.

    A journal entry carries its accounts on its *lines*, so `txn.account_id` is
    None and the header-driven path above has nothing to work from. Left there,
    the entry existed only as `transaction_lines` — no register row, no account
    balance, nothing in the trial balance or on either report — while the API
    still answered success.
    """
    index = ContraIndex(db, txn.company_id)
    lines = (
        db.query(TransactionLine)
        .filter(TransactionLine.transaction_id == txn.id)
        .order_by(TransactionLine.line_number, TransactionLine.id)
        .all()
    )
    #: (account it posts to, debit-positive amount, line memo)
    posting: list[tuple[int, float, str | None]] = [
        (line.account_id, line.amount, line.description)
        for line in lines
        if line.account_id
        and line.amount
        and index.hosts_register(line.account_id)
    ]
    # One side alone is not an entry; the contra path owns the header-driven case.
    if len(posting) < 2:
        return None

    rows: list[RegisterTransaction] = []
    for position, (account_id, amount, description) in enumerate(posting):
        # A line's `amount` is debit-positive for its *own* account, while a
        # register row's signed amount is read against the account it posts
        # against — the opposite sign.
        payment, deposit = register_columns(-amount, index.account_type(account_id))
        # Two sides name each other; a wider entry is a split, as elsewhere.
        against = (
            index.full_path(posting[1 - position][0])
            if len(posting) == 2
            else SPLIT_ACCOUNT_NAME
        )
        rows.append(
            RegisterTransaction(
                company_id=txn.company_id,
                account_id=account_id,
                transaction_id=txn.id,
                txn_date=txn.txn_date,
                ref_no=txn.txn_number,
                txn_type=txn.txn_type,
                payee=_get_payee(txn),
                account_name=against,
                memo=description or txn.memo,
                payment=payment,
                deposit=deposit,
                is_reconciled=False,
            )
        )

    for row in rows:
        db.add(row)
    db.flush()
    for account_id in sorted({row.account_id for row in rows}):
        recalculate_account_balance(db, account_id)
    return rows[0]


def sync_register_on_create(db: Session, txn: Transaction) -> RegisterTransaction | None:
    """Create or update a RegisterTransaction entry for a newly created Transaction."""
    if not txn.account_id:
        # A journal names its accounts on its lines, so it still has an entry to post.
        if txn.txn_type == JOURNAL_TXN_TYPE:
            return _post_journal_lines(db, txn)
        return None

    account = db.query(Account).filter(Account.id == txn.account_id).first()
    if not account:
        return None

    payment, deposit = _get_payment_deposit(txn.txn_type, txn.total, account.account_type)

    # Check if a register entry already exists (handles DB reset edge cases)
    existing = _primary_register_row(db, txn)
    if existing:
        old_account_id = existing.account_id
        existing.company_id = txn.company_id
        existing.account_id = txn.account_id
        existing.txn_date = txn.txn_date
        existing.ref_no = txn.txn_number
        existing.txn_type = txn.txn_type
        existing.payee = _get_payee(txn)
        existing.account_name = _distribution_account_name(txn, account)
        existing.memo = txn.memo
        existing.payment = payment
        existing.deposit = deposit
        db.flush()
        touched = sync_contra_row(db, existing) | {txn.account_id}
        if old_account_id is not None:
            touched.add(old_account_id)
        for account_id in sorted(touched):
            recalculate_account_balance(db, account_id)
        return existing

    reg_txn = RegisterTransaction(
        company_id=txn.company_id,
        account_id=txn.account_id,
        transaction_id=txn.id,
        txn_date=txn.txn_date,
        ref_no=txn.txn_number,
        txn_type=txn.txn_type,
        payee=_get_payee(txn),
        # The *distribution* account, as every other sync path resolves it. Naming
        # the register's own account instead left the row one-sided: no contra row
        # could be derived from it and the P&L, which reads this column, saw
        # nothing — so a newly posted journal's revenue reached no report at all.
        account_name=_distribution_account_name(txn, account),
        memo=txn.memo,
        payment=payment,
        deposit=deposit,
        is_reconciled=False,
    )
    db.add(reg_txn)
    db.flush()

    for account_id in sorted(sync_contra_row(db, reg_txn) | {txn.account_id}):
        recalculate_account_balance(db, account_id)
    return reg_txn


def sync_register_on_update(db: Session, txn: Transaction) -> RegisterTransaction | None:
    """Update the RegisterTransaction entry for an updated Transaction."""
    reg_txn = _primary_register_row(db, txn)

    if not reg_txn:
        # No existing register entry — create one
        return sync_register_on_create(db, txn)

    if not txn.account_id:
        # Drop every existing side, then let create re-post it. A journal rebuilds
        # from its edited lines; anything else genuinely lost its account and stays
        # removed, as before.
        sync_register_on_delete(db, txn)
        return sync_register_on_create(db, txn)

    old_account_id = reg_txn.account_id
    # A dangling account_id must not abort the update: the row would keep the
    # old date and amount while the transaction moved on. `account` is optional
    # here for that reason — `_distribution_account_name` already handles None,
    # and an unknown type falls through `_get_payment_deposit`'s normal rules.
    account = db.query(Account).filter(Account.id == txn.account_id).first()
    payment, deposit = _get_payment_deposit(
        txn.txn_type, txn.total, account.account_type if account else ""
    )

    reg_txn.account_id = txn.account_id
    reg_txn.txn_date = txn.txn_date
    reg_txn.ref_no = txn.txn_number
    reg_txn.txn_type = txn.txn_type
    reg_txn.payee = _get_payee(txn)
    reg_txn.account_name = _distribution_account_name(txn, account)
    reg_txn.memo = txn.memo
    reg_txn.payment = payment
    reg_txn.deposit = deposit
    db.flush()

    touched = sync_contra_row(db, reg_txn) | {txn.account_id, old_account_id}
    for account_id in sorted(touched):
        recalculate_account_balance(db, account_id)

    return reg_txn


def sync_register_on_delete(db: Session, txn: Transaction) -> None:
    """Delete every RegisterTransaction row for a deleted Transaction.

    Both sides go: a half-deleted entry would leave one register moving without
    the other, which is the defect double entry exists to prevent.
    """
    rows = rows_for_transaction(db, txn.id)
    if not rows:
        return

    account_ids = {row.account_id for row in rows}
    for row in rows:
        db.delete(row)
    db.flush()
    for account_id in sorted(account_ids):
        recalculate_account_balance(db, account_id)


def sync_register_for_bank_txn_post(db: Session, bank_txn: "BankTransaction") -> RegisterTransaction | None:  # type: ignore[name-defined]  # noqa: F821
    """Create a RegisterTransaction when a bank transaction is posted."""

    if not bank_txn.account_id:
        return None

    account = db.query(Account).filter(Account.id == bank_txn.account_id).first()
    if not account:
        return None

    # Determine payment vs deposit from spent/received
    payment = abs(bank_txn.spent) if bank_txn.spent else None
    deposit = abs(bank_txn.received) if bank_txn.received else None

    # Determine txn_type from category or default
    txn_type = "Expense" if payment else "Deposit"

    reg_txn = RegisterTransaction(
        company_id=bank_txn.company_id,
        account_id=bank_txn.account_id,
        transaction_id=None,
        txn_date=bank_txn.txn_date,
        ref_no=None,
        txn_type=txn_type,
        payee=bank_txn.payee_name,
        account_name=account.display_name or account.name if hasattr(account, "display_name") else account.name,
        memo=bank_txn.memo,
        payment=payment,
        deposit=deposit,
        is_reconciled=False,
    )
    db.add(reg_txn)
    db.flush()

    # Store the register transaction ID on the bank transaction for later cleanup
    # We use a convention: store as ref_no = "bank_txn:{id}"
    reg_txn.ref_no = f"bank_txn:{bank_txn.id}"
    db.flush()

    recalculate_account_balance(db, bank_txn.account_id)
    return reg_txn


def sync_register_for_bank_txn_unpost(db: Session, bank_txn: "BankTransaction") -> None:  # type: ignore[name-defined]  # noqa: F821
    """Remove the RegisterTransaction when a bank transaction is un-posted (undo/exclude)."""
    reg_txn = (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.ref_no == f"bank_txn:{bank_txn.id}")
        .first()
    )
    if not reg_txn:
        return

    account_id = reg_txn.account_id
    db.delete(reg_txn)
    db.flush()
    recalculate_account_balance(db, account_id)


def recalculate_account_balance(db: Session, account_id: int) -> None:
    """Recalculate Account.balance using last reconciliation ending balance as base.

    balance = last_reconciled_statement_balance
              + unreconciled_deposits - unreconciled_payments
    This ensures reconciliation-set balances are preserved and only new
    unreconciled activity adjusts the running balance.
    """
    from app.models.reconciliation import Reconciliation  # avoid circular

    # Find the last completed reconciliation for this account
    last_recon = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.account_id == account_id,
            Reconciliation.status == "completed",
        )
        .order_by(Reconciliation.completed_date.desc(), Reconciliation.id.desc())
        .first()
    )

    base_balance = last_recon.statement_balance if last_recon else 0.0

    # Sum only unreconciled register transactions
    result = (
        db.query(
            func.coalesce(func.sum(RegisterTransaction.deposit), 0),
            func.coalesce(func.sum(RegisterTransaction.payment), 0),
        )
        .filter(
            RegisterTransaction.account_id == account_id,
            RegisterTransaction.is_reconciled == False,  # noqa: E712
        )
        .first()
    )

    unreconciled_deposits = float(result[0]) if result else 0.0
    unreconciled_payments = float(result[1]) if result else 0.0

    account = db.query(Account).filter(Account.id == account_id).first()
    if account:
        account.balance = base_balance + unreconciled_deposits - unreconciled_payments
        db.flush()
