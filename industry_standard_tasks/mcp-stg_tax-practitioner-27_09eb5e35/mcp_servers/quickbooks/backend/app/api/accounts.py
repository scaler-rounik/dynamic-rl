"""Account (Chart of Accounts) API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Account
from app.models.bank_transaction import BankTransaction
from app.models.company import Company
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction, TransactionLine
from app.schemas.account import (
    AccountCreate,
    AccountDisconnectResponse,
    AccountList,
    AccountResponse,
    AccountUpdate,
)
from app.schemas.register import (
    RegisterEntry,
    RegisterEntryDetail,
    RegisterResponse,
    RegisterTransactionUpdate,
)
from app.services.register_sync import recalculate_account_balance

router = APIRouter(prefix="/accounts", tags=["accounts"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.get("", response_model=AccountList)
def list_accounts(
    account_type: str | None = None,
    is_active: bool | None = None,
    db: Session = DbSession,
) -> AccountList:
    """List all chart-of-accounts entries."""
    query = db.query(Account).filter(Account.company_id == DEFAULT_COMPANY_ID)

    if account_type is not None:
        query = query.filter(Account.account_type == account_type)
    if is_active is not None:
        query = query.filter(Account.is_active == is_active)

    accounts = query.order_by(Account.name).all()
    return AccountList(
        accounts=[AccountResponse.model_validate(a) for a in accounts],
        total=len(accounts),
    )


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(account_id: int, db: Session = DbSession) -> AccountResponse:
    """Get a single account by ID."""
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return AccountResponse.model_validate(account)


@router.post("", response_model=AccountResponse, status_code=201)
def create_account(
    body: AccountCreate, db: Session = DbSession
) -> AccountResponse:
    """Create a new account for the company."""
    _get_company(db)
    account = Account(company_id=DEFAULT_COMPANY_ID, **body.model_dump())
    db.add(account)
    db.commit()
    db.refresh(account)
    return AccountResponse.model_validate(account)


@router.patch("/{account_id}", response_model=AccountResponse)
def update_account(
    account_id: int, body: AccountUpdate, db: Session = DbSession
) -> AccountResponse:
    """Partially update an account."""
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(account, field, value)

    db.commit()
    db.refresh(account)
    return AccountResponse.model_validate(account)


@router.post("/{account_id}/disconnect", response_model=AccountDisconnectResponse)
def disconnect_account(
    account_id: int, db: Session = DbSession
) -> AccountDisconnectResponse:
    """Drop an account's bank feed, discarding its still-pending transactions.

    Anything already posted to the books stays put — only the unreviewed queue goes,
    which is what the confirmation dialog warns about.
    """
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    removed = (
        db.query(BankTransaction)
        .filter(
            BankTransaction.account_id == account_id,
            BankTransaction.company_id == DEFAULT_COMPANY_ID,
            BankTransaction.status == "pending",
        )
        .delete(synchronize_session=False)
    )
    account.is_bank_connected = False

    db.commit()
    db.refresh(account)
    return AccountDisconnectResponse(
        account=AccountResponse.model_validate(account),
        removed_pending_transactions=removed or 0,
    )


@router.get("/{account_id}/register", response_model=RegisterResponse)
def get_account_register(
    account_id: int, db: Session = DbSession
) -> RegisterResponse:
    """Get the bank register for an account."""
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    rows = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.account_id == account_id,
            RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .order_by(RegisterTransaction.txn_date.desc(), RegisterTransaction.id.desc())
        .all()
    )

    # Build entries with running balance (newest first)
    entries: list[RegisterEntry] = []
    # Use the account's QB balance as the ending balance
    ending_balance = account.balance or 0.0

    # Running balance starts from ending_balance for the most recent
    running = ending_balance
    for row in rows:
        entries.append(
            RegisterEntry(
                id=row.id,
                transaction_id=row.transaction_id,
                date=row.txn_date,
                ref_no=row.ref_no,
                txn_type=row.txn_type,
                payee=row.payee,
                account=row.account_name,
                memo=row.memo,
                payment=row.payment,
                deposit=row.deposit,
                is_reconciled=row.is_reconciled,
                balance=running,
            )
        )
        # Walk backwards: subtract deposit, add payment
        if row.deposit:
            running -= row.deposit
        if row.payment:
            running += row.payment

    return RegisterResponse(
        account_id=account.id,
        account_name=account.display_name or account.name,
        account_type=account.account_type,
        bank_balance=account.bank_balance if account.bank_balance is not None else 0.0,
        ending_balance=ending_balance,
        entries=entries,
        total=len(entries),
    )


@router.get("/register-transactions/{txn_id}", response_model=RegisterEntryDetail)
def get_register_transaction(
    txn_id: int, db: Session = DbSession
) -> RegisterEntryDetail:
    """Get a single register transaction by ID."""
    row = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.id == txn_id,
            RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Register transaction not found")

    account = (
        db.query(Account)
        .filter(Account.id == row.account_id)
        .first()
    )

    return RegisterEntryDetail(
        id=row.id,
        date=row.txn_date,
        ref_no=row.ref_no,
        txn_type=row.txn_type,
        payee=row.payee,
        account=row.account_name,
        memo=row.memo,
        payment=row.payment,
        deposit=row.deposit,
        is_reconciled=row.is_reconciled,
        account_id=row.account_id,
        account_name=(account.display_name or account.name) if account else "",
        created_at=str(row.created_at) if row.created_at else None,
    )


@router.patch(
    "/register-transactions/{txn_id}", response_model=RegisterEntryDetail
)
def update_register_transaction(
    txn_id: int,
    body: RegisterTransactionUpdate,
    db: Session = DbSession,
) -> RegisterEntryDetail:
    """Partially update a register transaction (payee, memo, payment, date)."""
    row = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.id == txn_id,
            RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Register transaction not found")

    update_data = body.model_dump(exclude_unset=True)
    monetary_changed = (
        "payment" in update_data and update_data["payment"] != row.payment
    ) or ("deposit" in update_data and update_data["deposit"] != row.deposit)
    if "date" in update_data:
        row.txn_date = update_data["date"]
    if "ref_no" in update_data:
        row.ref_no = update_data["ref_no"]
    if "payee" in update_data:
        row.payee = update_data["payee"]
    if "account_name" in update_data:
        row.account_name = update_data["account_name"]
    if "memo" in update_data:
        row.memo = update_data["memo"]
    if "payment" in update_data:
        row.payment = update_data["payment"]
    if "deposit" in update_data:
        row.deposit = update_data["deposit"]

    # Sync changes to the linked transaction if one exists
    if row.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == row.transaction_id).first()
        if txn:
            if "date" in update_data:
                txn.txn_date = update_data["date"]
            if "payee" in update_data:
                txn.payee_name = update_data["payee"]
            if "memo" in update_data:
                txn.memo = update_data["memo"]
            if monetary_changed:
                new_total = (row.payment or 0) if row.payment else (row.deposit or 0)
                # Re-deriving these from the new total alone would drop the tax
                # split and re-open a transaction that has already been paid, so
                # carry both across the change.
                already_paid = (txn.total or 0) - (txn.balance_due or 0)
                txn.total = new_total
                txn.subtotal = new_total - (txn.tax_amount or 0)
                txn.balance_due = max(new_total - already_paid, 0)
                # Update all transaction lines proportionally to preserve sum invariant
                lines = (
                    db.query(TransactionLine)
                    .filter(TransactionLine.transaction_id == txn.id)
                    .order_by(TransactionLine.line_number)
                    .all()
                )
                if lines:
                    lines_sum = sum(line.amount or 0 for line in lines)
                    for line in lines:
                        if lines_sum > 0:
                            line.amount = round(new_total * ((line.amount or 0) / lines_sum), 2)
                        else:
                            line.amount = round(new_total / len(lines), 2)
                        if line.quantity and line.quantity != 0:
                            line.unit_price = line.amount / line.quantity
                        else:
                            line.unit_price = line.amount

    db.commit()
    db.refresh(row)

    if monetary_changed:
        recalculate_account_balance(db, row.account_id)
        db.commit()

    account = db.query(Account).filter(Account.id == row.account_id).first()

    return RegisterEntryDetail(
        id=row.id,
        date=row.txn_date,
        ref_no=row.ref_no,
        txn_type=row.txn_type,
        payee=row.payee,
        account=row.account_name,
        memo=row.memo,
        payment=row.payment,
        deposit=row.deposit,
        is_reconciled=row.is_reconciled,
        account_id=row.account_id,
        account_name=(account.display_name or account.name) if account else "",
        created_at=str(row.created_at) if row.created_at else None,
    )


@router.delete("/register-transactions/{txn_id}", status_code=204)
def delete_register_transaction(
    txn_id: int,
    db: Session = DbSession,
) -> None:
    """Delete a register transaction."""
    row = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.id == txn_id,
            RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Register transaction not found")

    account_id = row.account_id
    db.delete(row)
    db.commit()

    recalculate_account_balance(db, account_id)
    db.commit()
