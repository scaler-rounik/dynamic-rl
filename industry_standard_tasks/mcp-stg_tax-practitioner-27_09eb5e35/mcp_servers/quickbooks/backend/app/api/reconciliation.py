"""Reconciliation API routes."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Account
from app.models.reconciliation import Reconciliation, ReconciliationItem
from app.models.register_transaction import RegisterTransaction
from app.models.company import Company
from app.services.register_sync import recalculate_account_balance
from app.schemas.reconciliation import (
    ReconcileAccountResponse,
    ReconcileEditInfoRequest,
    ReconcileHistoryItem,
    ReconcileHistoryResponse,
    ReconcileSetupResponse,
    ReconcileSaveResponse,
    ReconcileStartRequest,
    ReconcileStartResponse,
    ReconcileSummaryResponse,
    ReconcileSummaryRow,
    ReconcileToggleRequest,
    ReconcileTransactionItem,
)

router = APIRouter(prefix="/reconciliations", tags=["reconciliations"])

DEFAULT_COMPANY_ID = 1


_CHARGE_TXN_TYPES = ("Service Charge", "Interest Earned", "Finance Charge")


def _starts_cleared(rt: RegisterTransaction) -> int:
    """QBO opens a session with nothing ticked except the charges entered on the setup screen."""
    return 1 if rt.txn_type in _CHARGE_TXN_TYPES else 0


def _get_account(db: Session, account_id: int) -> Account:
    """Fetch an account or raise 404."""
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


def _get_beginning_balance(db: Session, account_id: int) -> float:
    """Last completed reconciliation's ending balance, else the balance net of unreconciled rows."""
    last_recon = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.account_id == account_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
            Reconciliation.status == "completed",
        )
        .order_by(Reconciliation.completed_date.desc(), Reconciliation.id.desc())
        .first()
    )
    if last_recon:
        return last_recon.statement_balance
    # First reconciliation: the balance minus everything not yet reconciled. The raw
    # balance already includes the unreconciled rows the session lists for clearing,
    # so starting from it counted each of them twice.
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        return 0.0
    unreconciled_net = (
        db.query(
            func.coalesce(
                func.sum(
                    func.coalesce(RegisterTransaction.deposit, 0)
                    - func.coalesce(RegisterTransaction.payment, 0)
                ),
                0,
            )
        )
        .filter(
            RegisterTransaction.account_id == account_id,
            RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
            RegisterTransaction.is_reconciled == False,  # noqa: E712
        )
        .scalar()
    )
    return round((account.balance or 0.0) - float(unreconciled_net or 0.0), 2)


def _build_reconcile_response(
    db: Session, reconciliation: Reconciliation
) -> ReconcileAccountResponse:
    """Build the full reconcile account response with computed balances."""
    account = _get_account(db, reconciliation.account_id)

    items = (
        db.query(ReconciliationItem)
        .filter(ReconciliationItem.reconciliation_id == reconciliation.id)
        .all()
    )

    transactions: list[ReconcileTransactionItem] = []
    charges_count = 0
    charges_total = 0.0
    payments_count = 0
    payments_total = 0.0
    cleared_charges = 0.0
    cleared_payments = 0.0

    for item in items:
        rt = item.register_transaction
        is_cleared = bool(item.is_cleared)

        charge = rt.payment  # payment out = charge
        payment_amt = rt.deposit  # deposit in = payment

        txn_item = ReconcileTransactionItem(
            id=rt.id,
            transaction_id=rt.transaction_id,
            txn_date=rt.txn_date,
            txn_type=rt.txn_type,
            ref_no=rt.ref_no,
            account=rt.account_name,
            payee=rt.payee,
            memo=rt.memo,
            charge=charge,
            payment_amount=payment_amt,
            is_cleared=is_cleared,
        )
        transactions.append(txn_item)

        if charge and charge > 0:
            charges_count += 1
            charges_total += charge
            if is_cleared:
                cleared_charges += charge

        if payment_amt and payment_amt > 0:
            payments_count += 1
            payments_total += payment_amt
            if is_cleared:
                cleared_payments += payment_amt

    beginning_balance = reconciliation.beginning_balance
    cleared_balance = beginning_balance - cleared_charges + cleared_payments
    difference = reconciliation.statement_balance - cleared_balance

    # Update reconciliation record
    reconciliation.cleared_balance = cleared_balance
    reconciliation.difference = difference
    db.commit()

    # Resolve account names for charge fields
    svc_acct_name = None
    if reconciliation.service_charge_account_id:
        svc_acct = db.get(Account,reconciliation.service_charge_account_id)
        svc_acct_name = svc_acct.name if svc_acct else None
    int_acct_name = None
    if reconciliation.interest_earned_account_id:
        int_acct = db.get(Account,reconciliation.interest_earned_account_id)
        int_acct_name = int_acct.name if int_acct else None
    fin_acct_name = None
    if reconciliation.finance_charge_account_id:
        fin_acct = db.get(Account,reconciliation.finance_charge_account_id)
        fin_acct_name = fin_acct.name if fin_acct else None

    return ReconcileAccountResponse(
        reconciliation_id=reconciliation.id,
        account_id=reconciliation.account_id,
        account_name=account.display_name or account.name,
        account_type=account.account_type,
        statement_date=reconciliation.statement_date,
        statement_balance=reconciliation.statement_balance,
        beginning_balance=beginning_balance,
        cleared_balance=cleared_balance,
        difference=difference,
        charges_count=charges_count,
        charges_total=charges_total,
        payments_count=payments_count,
        payments_total=payments_total,
        transactions=transactions,
        service_charge_date=reconciliation.service_charge_date,
        service_charge_amount=reconciliation.service_charge_amount or 0,
        service_charge_account_id=reconciliation.service_charge_account_id,
        service_charge_account_name=svc_acct_name,
        interest_earned_date=reconciliation.interest_earned_date,
        interest_earned_amount=reconciliation.interest_earned_amount or 0,
        interest_earned_account_id=reconciliation.interest_earned_account_id,
        interest_earned_account_name=int_acct_name,
        finance_charge_date=reconciliation.finance_charge_date,
        finance_charge_amount=reconciliation.finance_charge_amount or 0,
        finance_charge_account_id=reconciliation.finance_charge_account_id,
        finance_charge_account_name=fin_acct_name,
    )


@router.get("/setup", response_model=ReconcileSetupResponse)
def get_reconcile_setup(
    account_id: int, db: Session = DbSession
) -> ReconcileSetupResponse:
    """Get setup data for the reconcile page."""
    account = _get_account(db, account_id)
    beginning_balance = _get_beginning_balance(db, account_id)

    return ReconcileSetupResponse(
        account_id=account.id,
        account_name=account.display_name or account.name,
        account_type=account.account_type,
        beginning_balance=beginning_balance,
    )


@router.post("/start", response_model=ReconcileStartResponse)
def start_reconciliation(
    body: ReconcileStartRequest, db: Session = DbSession
) -> ReconcileStartResponse:
    """Start a new reconciliation session."""
    account = _get_account(db, body.account_id)

    # Prevent duplicate in-progress reconciliations for the same account
    existing = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.account_id == body.account_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
            Reconciliation.status == "in_progress",
        )
        .first()
    )
    if existing:
        # Update the existing in-progress reconciliation with new values
        existing.statement_balance = body.statement_balance
        existing.statement_date = body.statement_date
        existing.service_charge_date = body.service_charge_date
        existing.service_charge_amount = body.service_charge_amount
        existing.service_charge_account_id = body.service_charge_account_id
        existing.interest_earned_date = body.interest_earned_date
        existing.interest_earned_amount = body.interest_earned_amount
        existing.interest_earned_account_id = body.interest_earned_account_id
        existing.finance_charge_date = body.finance_charge_date
        existing.finance_charge_amount = body.finance_charge_amount
        existing.finance_charge_account_id = body.finance_charge_account_id
        existing.beginning_balance = _get_beginning_balance(db, body.account_id)

        # Delete stale ReconciliationItem rows so they can be regenerated
        db.query(ReconciliationItem).filter(
            ReconciliationItem.reconciliation_id == existing.id,
        ).delete()

        # Delete orphaned charge register transactions from previous start
        _delete_charge_transactions(db, body.account_id)

        db.flush()

        # Re-create charge transactions with updated values
        _create_charge_transactions(db, body, account)

        # Re-populate reconciliation items from unreconciled register txns
        unreconciled = (
            db.query(RegisterTransaction)
            .filter(
                RegisterTransaction.account_id == body.account_id,
                RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
                RegisterTransaction.is_reconciled == False,  # noqa: E712
                RegisterTransaction.txn_date <= body.statement_date,
            )
            .order_by(RegisterTransaction.txn_date.asc(), RegisterTransaction.id.asc())
            .all()
        )
        for rt in unreconciled:
            item = ReconciliationItem(
                reconciliation_id=existing.id,
                register_transaction_id=rt.id,
                is_cleared=_starts_cleared(rt),
            )
            db.add(item)

        db.commit()
        return ReconcileStartResponse(
            reconciliation_id=existing.id,
            account_id=existing.account_id,
        )

    beginning_balance = _get_beginning_balance(db, body.account_id)

    reconciliation = Reconciliation(
        company_id=DEFAULT_COMPANY_ID,
        account_id=body.account_id,
        statement_date=body.statement_date,
        statement_balance=body.statement_balance,
        beginning_balance=beginning_balance,
        status="in_progress",
        service_charge_date=body.service_charge_date,
        service_charge_amount=body.service_charge_amount,
        service_charge_account_id=body.service_charge_account_id,
        interest_earned_date=body.interest_earned_date,
        interest_earned_amount=body.interest_earned_amount,
        interest_earned_account_id=body.interest_earned_account_id,
        finance_charge_date=body.finance_charge_date,
        finance_charge_amount=body.finance_charge_amount,
        finance_charge_account_id=body.finance_charge_account_id,
    )
    db.add(reconciliation)
    db.flush()

    # Create journal entries for service charges / interest / finance charges
    _create_charge_transactions(db, body, account)

    # Populate reconciliation items from unreconciled register transactions
    unreconciled = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.account_id == body.account_id,
            RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
            RegisterTransaction.is_reconciled == False,  # noqa: E712
            RegisterTransaction.txn_date <= body.statement_date,
        )
        .order_by(RegisterTransaction.txn_date.asc(), RegisterTransaction.id.asc())
        .all()
    )

    for rt in unreconciled:
        item = ReconciliationItem(
            reconciliation_id=reconciliation.id,
            register_transaction_id=rt.id,
            is_cleared=_starts_cleared(rt),
        )
        db.add(item)

    db.commit()
    db.refresh(reconciliation)

    return ReconcileStartResponse(
        reconciliation_id=reconciliation.id,
        account_id=reconciliation.account_id,
    )


def _delete_charge_transactions(db: Session, account_id: int) -> None:
    """Delete unreconciled charge register transactions for an account.

    These are created during /start and should be cleaned up when re-starting.
    """
    db.query(RegisterTransaction).filter(
        RegisterTransaction.account_id == account_id,
        RegisterTransaction.company_id == DEFAULT_COMPANY_ID,
        RegisterTransaction.txn_type.in_(_CHARGE_TXN_TYPES),
        RegisterTransaction.is_reconciled == False,  # noqa: E712
    ).delete(synchronize_session="fetch")
    db.flush()
    recalculate_account_balance(db, account_id)


def _create_charge_transactions(
    db: Session, body: ReconcileStartRequest, account: Account
) -> None:
    """Create register transactions for service/interest/finance charges."""
    if body.service_charge_amount and body.service_charge_amount > 0:
        svc_account = None
        if body.service_charge_account_id:
            svc_account = db.get(Account,body.service_charge_account_id)
        rt = RegisterTransaction(
            company_id=DEFAULT_COMPANY_ID,
            account_id=account.id,
            txn_date=body.service_charge_date or body.statement_date,
            txn_type="Service Charge",
            payee=None,
            account_name=svc_account.name if svc_account else None,
            memo="Service Charge",
            payment=body.service_charge_amount,
            deposit=None,
            is_reconciled=False,
        )
        db.add(rt)

    if body.interest_earned_amount and body.interest_earned_amount > 0:
        int_account = None
        if body.interest_earned_account_id:
            int_account = db.get(Account,body.interest_earned_account_id)
        rt = RegisterTransaction(
            company_id=DEFAULT_COMPANY_ID,
            account_id=account.id,
            txn_date=body.interest_earned_date or body.statement_date,
            txn_type="Interest Earned",
            payee=None,
            account_name=int_account.name if int_account else None,
            memo="Interest Earned",
            payment=None,
            deposit=body.interest_earned_amount,
            is_reconciled=False,
        )
        db.add(rt)

    if body.finance_charge_amount and body.finance_charge_amount > 0:
        fin_account = None
        if body.finance_charge_account_id:
            fin_account = db.get(Account,body.finance_charge_account_id)
        rt = RegisterTransaction(
            company_id=DEFAULT_COMPANY_ID,
            account_id=account.id,
            txn_date=body.finance_charge_date or body.statement_date,
            txn_type="Finance Charge",
            payee=None,
            account_name=fin_account.name if fin_account else None,
            memo="Finance Charge",
            payment=body.finance_charge_amount,
            deposit=None,
            is_reconciled=False,
        )
        db.add(rt)

    db.flush()
    recalculate_account_balance(db, account.id)


@router.get("/summary", response_model=ReconcileSummaryResponse)
def get_reconciliation_summary(db: Session = DbSession) -> ReconcileSummaryResponse:
    """Latest completed reconciliation per account — the Summary report."""
    completed = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
            Reconciliation.status == "completed",
        )
        .order_by(Reconciliation.statement_date.desc(), Reconciliation.id.desc())
        .all()
    )

    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()

    rows: list[ReconcileSummaryRow] = []
    seen: set[int] = set()
    for recon in completed:
        if recon.account_id in seen:
            continue
        seen.add(recon.account_id)
        account = db.query(Account).filter(Account.id == recon.account_id).first()
        if account is None:
            continue
        rows.append(
            ReconcileSummaryRow(
                account_id=account.id,
                account_name=account.display_name or account.name,
                account_type=account.account_type,
                statement_date=recon.statement_date,
                reconciled_on=recon.completed_date,
            )
        )

    rows.sort(key=lambda r: r.account_name.lower())
    return ReconcileSummaryResponse(
        company_name=company.name if company else "",
        rows=rows,
    )


@router.get("/by-account/{account_id}", response_model=ReconcileAccountResponse)
def get_reconciliation_by_account(
    account_id: int, db: Session = DbSession
) -> ReconcileAccountResponse:
    """Get the latest in-progress reconciliation for an account."""
    reconciliation = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.account_id == account_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
            Reconciliation.status == "in_progress",
        )
        .order_by(Reconciliation.id.desc())
        .first()
    )
    if not reconciliation:
        raise HTTPException(status_code=404, detail="No active reconciliation for this account")

    return _build_reconcile_response(db, reconciliation)


@router.get("/{reconciliation_id}", response_model=ReconcileAccountResponse)
def get_reconciliation(
    reconciliation_id: int, db: Session = DbSession
) -> ReconcileAccountResponse:
    """Get full reconciliation data with transactions and computed balances."""
    reconciliation = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.id == reconciliation_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not reconciliation:
        raise HTTPException(status_code=404, detail="Reconciliation not found")

    return _build_reconcile_response(db, reconciliation)


@router.patch("/{reconciliation_id}/toggle", response_model=ReconcileAccountResponse)
def toggle_reconciliation_items(
    reconciliation_id: int,
    body: ReconcileToggleRequest,
    db: Session = DbSession,
) -> ReconcileAccountResponse:
    """Toggle cleared status for specified transactions."""
    reconciliation = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.id == reconciliation_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not reconciliation:
        raise HTTPException(status_code=404, detail="Reconciliation not found")
    if reconciliation.status == "completed":
        raise HTTPException(status_code=400, detail="Reconciliation is finalized and cannot be modified")

    # Update is_cleared for matching items
    cleared_val = 1 if body.is_cleared else 0
    cleared_date = datetime.utcnow().strftime("%Y-%m-%d") if body.is_cleared else None

    (
        db.query(ReconciliationItem)
        .filter(
            ReconciliationItem.reconciliation_id == reconciliation_id,
            ReconciliationItem.register_transaction_id.in_(
                body.register_transaction_ids
            ),
        )
        .update(
            {"is_cleared": cleared_val, "cleared_date": cleared_date},
            synchronize_session="fetch",
        )
    )
    db.flush()

    return _build_reconcile_response(db, reconciliation)


@router.patch("/{reconciliation_id}/edit-info", response_model=ReconcileAccountResponse)
def edit_reconciliation_info(
    reconciliation_id: int,
    body: ReconcileEditInfoRequest,
    db: Session = DbSession,
) -> ReconcileAccountResponse:
    """Update reconciliation statement info (Edit Info drawer)."""
    reconciliation = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.id == reconciliation_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not reconciliation:
        raise HTTPException(status_code=404, detail="Reconciliation not found")
    if reconciliation.status == "completed":
        raise HTTPException(status_code=400, detail="Reconciliation is finalized and cannot be modified")

    reconciliation.statement_balance = body.statement_balance
    reconciliation.statement_date = body.statement_date
    reconciliation.service_charge_date = body.service_charge_date
    reconciliation.service_charge_amount = body.service_charge_amount
    reconciliation.service_charge_account_id = body.service_charge_account_id
    reconciliation.interest_earned_date = body.interest_earned_date
    reconciliation.interest_earned_amount = body.interest_earned_amount
    reconciliation.interest_earned_account_id = body.interest_earned_account_id
    reconciliation.finance_charge_date = body.finance_charge_date
    reconciliation.finance_charge_amount = body.finance_charge_amount
    reconciliation.finance_charge_account_id = body.finance_charge_account_id
    db.flush()

    return _build_reconcile_response(db, reconciliation)


@router.post("/{reconciliation_id}/save", response_model=ReconcileSaveResponse)
def save_reconciliation(
    reconciliation_id: int, db: Session = DbSession
) -> ReconcileSaveResponse:
    """Save current reconciliation state for later."""
    reconciliation = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.id == reconciliation_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not reconciliation:
        raise HTTPException(status_code=404, detail="Reconciliation not found")

    db.commit()
    return ReconcileSaveResponse(
        status="saved",
        message="Reconciliation saved for later.",
    )


@router.post("/{reconciliation_id}/finish", response_model=ReconcileSaveResponse)
def finish_reconciliation(
    reconciliation_id: int, db: Session = DbSession
) -> ReconcileSaveResponse:
    """Complete the reconciliation - mark cleared items as reconciled."""
    reconciliation = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.id == reconciliation_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not reconciliation:
        raise HTTPException(status_code=404, detail="Reconciliation not found")

    # Get all cleared items
    cleared_items = (
        db.query(ReconciliationItem)
        .filter(
            ReconciliationItem.reconciliation_id == reconciliation_id,
            ReconciliationItem.is_cleared == 1,
        )
        .all()
    )

    # Mark the corresponding register transactions as reconciled
    cleared_rt_ids = [item.register_transaction_id for item in cleared_items]
    if cleared_rt_ids:
        (
            db.query(RegisterTransaction)
            .filter(RegisterTransaction.id.in_(cleared_rt_ids))
            .update({"is_reconciled": True}, synchronize_session="fetch")
        )

    # Update reconciliation status
    reconciliation.status = "completed"
    reconciliation.completed_date = datetime.utcnow().strftime("%Y-%m-%d")

    # The statement balance becomes the base; anything left uncleared still counts.
    db.flush()
    recalculate_account_balance(db, reconciliation.account_id)

    db.commit()
    return ReconcileSaveResponse(
        status="completed",
        message="Reconciliation completed successfully.",
    )


@router.get("/history/{account_id}", response_model=ReconcileHistoryResponse)
def get_reconciliation_history(
    account_id: int, db: Session = DbSession
) -> ReconcileHistoryResponse:
    """Get reconciliation history for an account."""
    account = _get_account(db, account_id)

    completed = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.account_id == account_id,
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
            Reconciliation.status == "completed",
        )
        .order_by(Reconciliation.completed_date.desc(), Reconciliation.id.desc())
        .all()
    )

    items: list[ReconcileHistoryItem] = []
    for recon in completed:
        # Auto adjustment = ending balance - beginning balance - net cleared
        # (i.e. the difference that was auto-adjusted to make it balance)
        auto_adj = recon.statement_balance - recon.beginning_balance
        # Subtract net cleared transactions (deposits - charges)
        cleared_items = (
            db.query(ReconciliationItem)
            .filter(
                ReconciliationItem.reconciliation_id == recon.id,
                ReconciliationItem.is_cleared == 1,
            )
            .all()
        )
        net_cleared = 0.0
        for ci in cleared_items:
            rt = ci.register_transaction
            net_cleared += (rt.deposit or 0.0) - (rt.payment or 0.0)
        auto_adj = recon.statement_balance - recon.beginning_balance - net_cleared

        items.append(
            ReconcileHistoryItem(
                id=recon.id,
                statement_date=recon.statement_date,
                completed_date=recon.completed_date,
                ending_balance=recon.statement_balance,
                changes=0.0,
                auto_adjustment=round(auto_adj, 2),
                has_statement=True,
            )
        )

    return ReconcileHistoryResponse(
        account_id=account.id,
        account_name=account.display_name or account.name,
        items=items,
    )
