"""Bank transaction API routes."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.models.account import Account
from app.services.register_sync import (
    recalculate_account_balance,
    sync_register_for_bank_txn_post,
    sync_register_for_bank_txn_unpost,
)
from app.models.bank_transaction import BankTransaction, BankTransactionSplitLine
from app.models.transaction import Transaction
from app.schemas.bank_transaction import (
    BankAccountSummary,
    BankTransactionList,
    BankTransactionResponse,
    BankTransactionUpdate,
    BatchUpdateRequest,
    CategorizationHistoryResponse,
    CategorizationHistoryItem,
    SplitRequest,
    SplitLineResponse,
)


class MatchCandidate(BaseModel):
    id: int
    txn_type: str
    txn_number: str | None = None
    txn_date: str
    payee_name: str | None = None
    total: float
    balance_due: float
    status: str | None = None


class MatchCandidateList(BaseModel):
    matches: list[MatchCandidate]
    total: int
    type_counts: dict[str, int] = {}

router = APIRouter(prefix="/bank-transactions", tags=["bank-transactions"])

DEFAULT_COMPANY_ID = 1


@router.get("/accounts", response_model=list[BankAccountSummary])
def list_bank_accounts(db: Session = DbSession) -> list[BankAccountSummary]:
    """List bank/credit-card accounts with pending transaction counts."""
    # Every active bank/credit-card account, not just those that happen to have bank
    # transactions — an account with none (e.g. Visa) was silently dropped here while
    # the Home page's Bank accounts panel still listed it and counted its balance.
    accounts = (
        db.query(Account)
        .filter(
            Account.company_id == DEFAULT_COMPANY_ID,
            Account.account_type.in_(["Bank", "Credit Card"]),
            Account.is_active == True,  # noqa: E712
            Account.is_bank_connected == True,  # noqa: E712
        )
        .order_by(Account.id)
        .all()
    )
    ids = [a.id for a in accounts]

    summaries: list[BankAccountSummary] = []
    for acct_id in ids:
        account = db.query(Account).filter(Account.id == acct_id).first()
        if not account:
            continue

        pending_count = (
            db.query(func.count(BankTransaction.id))
            .filter(
                BankTransaction.account_id == acct_id,
                BankTransaction.company_id == DEFAULT_COMPANY_ID,
                BankTransaction.status == "pending",
            )
            .scalar()
            or 0
        )

        summaries.append(
            BankAccountSummary(
                id=acct_id,
                name=account.name,
                transaction_count=pending_count,
                # Fall back to the posted balance when the bank balance was never set,
                # matching the dashboard so both pages report the same figure.
                bank_balance=(
                    account.bank_balance
                    if account.bank_balance is not None
                    else (account.balance or 0.0)
                ),
                posted_balance=account.balance or 0.0,
            )
        )

    return summaries


@router.get("/matches", response_model=MatchCandidateList)
def list_match_candidates(
    amount: float | None = Query(None, description="Transaction amount to match"),
    date: str | None = Query(None, description="Transaction date YYYY-MM-DD"),
    date_from: str | None = Query(None, description="Filter from date YYYY-MM-DD"),
    date_to: str | None = Query(None, description="Filter to date YYYY-MM-DD"),
    record_type: str | None = Query(None, description="Filter by txn_type"),
    search: str | None = Query(None, description="Search payee or ref number"),
    all_matches: bool = Query(False, description="Return all matches without amount filter"),
    db: Session = DbSession,
) -> MatchCandidateList:
    """Return open transactions that could match a bank transaction."""
    query = (
        db.query(Transaction)
        .options(joinedload(Transaction.customer), joinedload(Transaction.vendor))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(
                ["Invoice", "Bill", "Expense", "Payment", "Check",
                 "Bill Payment", "Sales Receipt", "Deposit",
                 "cashexpense", "global_tax_pmt"]
            ),
        )
    )

    # For the inline match panel, use fuzzy amount matching
    # For the advanced match page (all_matches=true), show everything
    if not all_matches and amount is not None:
        tolerance = max(abs(amount) * 0.01, 0.01)
        query = query.filter(
            Transaction.total >= amount - tolerance,
            Transaction.total <= amount + tolerance,
        )

    # Date range filter
    if date_from:
        query = query.filter(Transaction.txn_date >= date_from)
    if date_to:
        query = query.filter(Transaction.txn_date <= date_to)

    # Record type filter
    if record_type:
        query = query.filter(Transaction.txn_type == record_type)

    # Search filter
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            or_(
                Transaction.payee_name.ilike(search_term),
                Transaction.txn_number.ilike(search_term),
            )
        )

    transactions = query.order_by(Transaction.txn_date.asc()).limit(100).all()

    candidates: list[MatchCandidate] = []
    type_counts: dict[str, int] = {}
    for t in transactions:
        payee = None
        if t.customer:
            payee = t.customer.display_name
        elif t.vendor:
            payee = t.vendor.display_name
        elif t.payee_name:
            payee = t.payee_name

        # Count by type
        ttype = t.txn_type or "Other"
        type_counts[ttype] = type_counts.get(ttype, 0) + 1

        candidates.append(
            MatchCandidate(
                id=t.id,
                txn_type=t.txn_type,
                txn_number=t.txn_number,
                txn_date=t.txn_date,
                payee_name=payee,
                total=t.total,
                balance_due=t.balance_due,
                status=t.status,
            )
        )

    return MatchCandidateList(
        matches=candidates,
        total=len(candidates),
        type_counts=type_counts,
    )


@router.get("", response_model=BankTransactionList)
def list_bank_transactions(
    account_id: int | None = None,
    status: str | None = Query(None, description="pending|posted|excluded"),
    from_date: str | None = Query(None, description="Start date YYYY-MM-DD"),
    to_date: str | None = Query(None, description="End date YYYY-MM-DD"),
    filter: str | None = Query(
        None,
        description=(
            "money_in|money_out|ready_to_post|suggested_matches|"
            "transfers|rules|missing_from_to|uncategorized|"
            "auto_post_match|auto_post_category|auto_post_all|"
            "requests_waiting|requests_replied|requests_completed"
        ),
    ),
    search: str | None = Query(None, description="Search description or payee name"),
    sort_by: str | None = Query("txn_date", description="Column to sort by"),
    sort_dir: str | None = Query("desc", description="Sort direction: asc|desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=300),
    db: Session = DbSession,
) -> BankTransactionList:
    """List bank transactions with optional filters."""
    query = db.query(BankTransaction).filter(
        BankTransaction.company_id == DEFAULT_COMPANY_ID
    )

    if account_id is not None:
        query = query.filter(BankTransaction.account_id == account_id)
    if search:
        term = f"%{search}%"
        query = query.filter(
            BankTransaction.description.ilike(term)
            | BankTransaction.payee_name.ilike(term)
            | BankTransaction.category.ilike(term)
            | BankTransaction.memo.ilike(term)
        )
    if status is not None:
        query = query.filter(BankTransaction.status == status)
    if from_date is not None:
        query = query.filter(BankTransaction.txn_date >= from_date)
    if to_date is not None:
        query = query.filter(BankTransaction.txn_date <= to_date)

    # Apply transaction type filter
    if filter == "money_in":
        query = query.filter(
            BankTransaction.received.isnot(None),
            BankTransaction.received > 0,
        )
    elif filter == "money_out":
        query = query.filter(
            BankTransaction.spent.isnot(None),
            BankTransaction.spent > 0,
        )
    elif filter == "ready_to_post":
        query = query.filter(BankTransaction.has_rule == True)  # noqa: E712
    elif filter == "suggested_matches":
        query = query.filter(BankTransaction.match_status == "suggested")
    elif filter == "transfers":
        query = query.filter(BankTransaction.category.ilike("%transfer%"))
    elif filter == "rules":
        query = query.filter(BankTransaction.has_rule == True)  # noqa: E712
    elif filter == "missing_from_to":
        query = query.filter(
            BankTransaction.payee_name.is_(None),
            BankTransaction.customer_id.is_(None),
            BankTransaction.vendor_id.is_(None),
        )
    elif filter == "uncategorized":
        query = query.filter(BankTransaction.category.is_(None))
    elif filter == "auto_post_match":
        query = query.filter(BankTransaction.post_method == "auto_match")
    elif filter == "auto_post_category":
        query = query.filter(BankTransaction.post_method == "auto_category")
    elif filter == "auto_post_all":
        query = query.filter(
            BankTransaction.post_method.in_(["auto_match", "auto_category"])
        )
    elif filter in ("requests_waiting", "requests_replied", "requests_completed"):
        # No request data in current model — return empty
        query = query.filter(False)

    total = query.count()

    sort_column_map = {
        "txn_date": BankTransaction.txn_date,
        "description": BankTransaction.description,
        "spent": BankTransaction.spent,
        "received": BankTransaction.received,
        "payee_name": BankTransaction.payee_name,
        "category": BankTransaction.category,
    }
    col = sort_column_map.get(sort_by or "txn_date", BankTransaction.txn_date)
    primary_order = col.asc() if sort_dir == "asc" else col.desc()
    id_order = BankTransaction.id.asc() if sort_dir == "asc" else BankTransaction.id.desc()
    transactions = (
        query.order_by(primary_order, id_order)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return BankTransactionList(
        transactions=[
            BankTransactionResponse.model_validate(t) for t in transactions
        ],
        total=total,
    )


@router.patch("/batch/update", response_model=list[BankTransactionResponse])
def batch_update_bank_transactions(
    body: BatchUpdateRequest, db: Session = DbSession
) -> list[BankTransactionResponse]:
    """Batch-update multiple bank transactions."""
    if not body.ids:
        raise HTTPException(status_code=400, detail="ids list must not be empty")
    txns = (
        db.query(BankTransaction)
        .filter(
            BankTransaction.id.in_(body.ids),
            BankTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .all()
    )
    found_ids = {t.id for t in txns}
    missing = set(body.ids) - found_ids
    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"Transactions not found: {sorted(missing)}",
        )
    update_data = body.update.model_dump(exclude_unset=True)
    # Capture old statuses before applying changes
    old_statuses = {txn.id: txn.status for txn in txns}
    for txn in txns:
        for field, value in update_data.items():
            setattr(txn, field, value)
        if update_data.get("status") == "posted" and not txn.post_method:
            txn.post_method = "manual"
    # Sync register transactions for status changes
    new_status = update_data.get("status")
    if new_status:
        for txn in txns:
            was_posted = old_statuses[txn.id] == "posted"
            is_posted = new_status == "posted"
            if not was_posted and is_posted:
                sync_register_for_bank_txn_post(db, txn)
            elif was_posted and not is_posted:
                sync_register_for_bank_txn_unpost(db, txn)
    db.commit()
    for txn in txns:
        db.refresh(txn)
    return [BankTransactionResponse.model_validate(t) for t in txns]


# Declared before "/{transaction_id}", which would otherwise match this path first.
@router.get("/categorization-history", response_model=CategorizationHistoryResponse)
def get_categorization_history(
    payee_name: str = Query(..., description="Payee name to look up history for"),
    db: Session = DbSession,
) -> CategorizationHistoryResponse:
    """Get categorization history for a payee across posted transactions."""
    rows = (
        db.query(
            BankTransaction.category,
            BankTransaction.category_account_id,
            func.count(BankTransaction.id).label("cnt"),
            func.max(BankTransaction.txn_date).label("last_date"),
        )
        .filter(
            BankTransaction.company_id == DEFAULT_COMPANY_ID,
            BankTransaction.status == "posted",
            BankTransaction.category.isnot(None),
            BankTransaction.payee_name.ilike(payee_name),
        )
        .group_by(BankTransaction.category, BankTransaction.category_account_id)
        .order_by(func.count(BankTransaction.id).desc())
        .all()
    )
    items = [
        CategorizationHistoryItem(
            category=row.category,
            category_account_id=row.category_account_id,
            count=row.cnt,
            last_used_date=row.last_date or "",
        )
        for row in rows
    ]
    return CategorizationHistoryResponse(items=items)


@router.get("/{transaction_id}", response_model=BankTransactionResponse)
def get_bank_transaction(
    transaction_id: int, db: Session = DbSession
) -> BankTransactionResponse:
    """Get a single bank transaction by ID."""
    txn = (
        db.query(BankTransaction)
        .filter(
            BankTransaction.id == transaction_id,
            BankTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return BankTransactionResponse.model_validate(txn)


@router.patch("/{transaction_id}", response_model=BankTransactionResponse)
def update_bank_transaction(
    transaction_id: int, body: BankTransactionUpdate, db: Session = DbSession
) -> BankTransactionResponse:
    """Partially update a single bank transaction."""
    txn = (
        db.query(BankTransaction)
        .filter(
            BankTransaction.id == transaction_id,
            BankTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Bank transaction not found")

    update_data = body.model_dump(exclude_unset=True)
    # Capture old status before applying changes
    old_status = txn.status
    for field, value in update_data.items():
        setattr(txn, field, value)

    if update_data.get("status") == "posted" and not txn.post_method:
        txn.post_method = "manual"

    # Sync register transactions for status changes
    new_status = update_data.get("status")
    if new_status and txn.account_id:
        was_posted = old_status == "posted"
        is_posted = new_status == "posted"
        if not was_posted and is_posted:
            sync_register_for_bank_txn_post(db, txn)
        elif was_posted and not is_posted:
            sync_register_for_bank_txn_unpost(db, txn)
    db.commit()
    db.refresh(txn)
    return BankTransactionResponse.model_validate(txn)


@router.get("/{transaction_id}/split", response_model=list[SplitLineResponse])
def get_split_lines(
    transaction_id: int, db: Session = DbSession
) -> list[SplitLineResponse]:
    """Get split lines for a bank transaction."""
    lines = (
        db.query(BankTransactionSplitLine)
        .filter(BankTransactionSplitLine.bank_transaction_id == transaction_id)
        .order_by(BankTransactionSplitLine.sort_order)
        .all()
    )
    return [SplitLineResponse.model_validate(ln) for ln in lines]


@router.post("/{transaction_id}/split", response_model=list[SplitLineResponse], status_code=201)
def create_split_lines(
    transaction_id: int, body: SplitRequest, db: Session = DbSession
) -> list[SplitLineResponse]:
    """Create split lines for a bank transaction. Validates total matches transaction amount."""
    txn = (
        db.query(BankTransaction)
        .filter(
            BankTransaction.id == transaction_id,
            BankTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Bank transaction not found")

    txn_amount = txn.spent or txn.received or 0.0
    split_total = round(sum(ln.amount for ln in body.lines), 2)
    if round(abs(txn_amount), 2) != round(abs(split_total), 2):
        raise HTTPException(
            status_code=400,
            detail=f"Split total ({split_total}) does not match transaction amount ({txn_amount})",
        )

    # Delete existing splits
    db.query(BankTransactionSplitLine).filter(
        BankTransactionSplitLine.bank_transaction_id == transaction_id
    ).delete()

    # Create new splits
    new_lines: list[BankTransactionSplitLine] = []
    for i, ln in enumerate(body.lines):
        split = BankTransactionSplitLine(
            bank_transaction_id=transaction_id,
            line_type=ln.line_type,
            category=ln.category,
            category_account_id=ln.category_account_id,
            amount=ln.amount,
            description=ln.description,
            item_id=ln.item_id,
            item_name=ln.item_name,
            qty=ln.qty,
            rate=ln.rate,
            sort_order=i,
        )
        db.add(split)
        new_lines.append(split)

    # Mark transaction category and payee as "--Split--"
    txn.category = "--Split--"
    txn.payee_name = "--Split--"
    db.commit()
    for ln in new_lines:
        db.refresh(ln)
    return [SplitLineResponse.model_validate(ln) for ln in new_lines]


@router.delete("/{transaction_id}/split", status_code=204)
def delete_split_lines(
    transaction_id: int, db: Session = DbSession
) -> None:
    """Remove all split lines for a bank transaction."""
    db.query(BankTransactionSplitLine).filter(
        BankTransactionSplitLine.bank_transaction_id == transaction_id
    ).delete()
    db.commit()
