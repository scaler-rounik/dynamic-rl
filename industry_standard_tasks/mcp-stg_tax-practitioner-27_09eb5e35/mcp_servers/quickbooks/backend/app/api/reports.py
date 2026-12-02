"""Report API routes."""

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Account
from app.models.company import Company
from app.models.transaction import Transaction, TransactionLine
from app.schemas.report import (
    AccountListReport,
    AccountListReportRow,
    AccountQuickReport,
    CustomerReport,
    ProfitAndLossReport,
    QuickReportGroup,
    QuickReportTransaction,
)
from app.services.customer_reports import (
    build_customer_groups,
    format_as_of,
    format_period,
    open_invoice_rows,
    transaction_list_rows,
)
from app.services.pnl_columns import DISPLAY_OPTIONS
from app.services.profit_and_loss import (
    add_maps,
    compute_sections,
    period_label,
    subtract_maps,
)

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _build_full_name(account: Account, account_map: dict[int, Account]) -> str:
    """Build hierarchical full name like 'Truck:Depreciation'."""
    parts: list[str] = []
    current: Account | None = account
    depth = 0
    while current and depth < 10:
        parts.insert(0, current.display_name or current.name)
        if current.parent_id and current.parent_id in account_map:
            current = account_map[current.parent_id]
        else:
            current = None
        depth += 1
    return ":".join(parts)


@router.get("/account-list", response_model=AccountListReport)
def get_account_list_report(db: Session = DbSession) -> AccountListReport:
    """Generate the Account List report."""
    company = _get_company(db)
    accounts = (
        db.query(Account)
        .filter(Account.company_id == DEFAULT_COMPANY_ID, Account.is_active.is_(True))
        .order_by(Account.name)
        .all()
    )

    account_map: dict[int, Account] = {a.id: a for a in accounts}

    rows: list[AccountListReportRow] = []
    total_balance = 0.0

    # Sort by full name for display
    accounts_with_names: list[tuple[str, Account]] = []
    for a in accounts:
        full_name = _build_full_name(a, account_map)
        accounts_with_names.append((full_name, a))

    accounts_with_names.sort(key=lambda x: x[0].lower())

    for full_name, a in accounts_with_names:
        rows.append(
            AccountListReportRow(
                id=a.id,
                full_name=full_name,
                account_type=a.account_type,
                detail_type=a.detail_type,
                description=a.description,
                balance=a.balance,
            )
        )
        total_balance += a.balance

    return AccountListReport(
        title="Account List",
        company_name=company.name,
        rows=rows,
        total_balance=total_balance,
    )


def _parse_iso(value: str | None) -> str | None:
    """Return `value` if it is an ISO date, else None."""
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


@router.get("/profit-and-loss", response_model=ProfitAndLossReport)
def get_profit_and_loss(
    from_date: str | None = None,
    to_date: str | None = None,
    accounting_method: str = "Accrual",
    report_period: str = "Last month",
    display_columns_by: str = "Total",
    db: Session = DbSession,
) -> ProfitAndLossReport:
    """Generate the Profit and Loss report for a period."""
    company = _get_company(db)
    method = "Cash" if accounting_method == "Cash" else "Accrual"
    grouping = display_columns_by if display_columns_by in DISPLAY_OPTIONS else "Total"
    # An open-ended period covers everything on record.
    window_start = _parse_iso(from_date) or "0001-01-01"
    window_end = _parse_iso(to_date) or "9999-12-31"

    sections, columns = compute_sections(
        db, DEFAULT_COMPANY_ID, window_start, window_end, method, grouping
    )
    income = sections["Income"]
    cogs = sections["Cost of Goods Sold"]
    expenses = sections["Expenses"]
    other_income = sections["Other Income"]
    other_expenses = sections["Other Expenses"]

    gross_profit = subtract_maps(income.totals, cogs.totals)
    net_operating_income = subtract_maps(gross_profit, expenses.totals)
    net_other_income = subtract_maps(other_income.totals, other_expenses.totals)

    return ProfitAndLossReport(
        company_name=company.name,
        period_label=period_label(from_date, to_date),
        from_date=from_date or "",
        to_date=to_date or "",
        report_period=report_period,
        accounting_method=method,
        display_columns_by=grouping,
        columns=columns,
        income=income,
        cost_of_goods_sold=cogs,
        gross_profit=gross_profit,
        expenses=expenses,
        net_operating_income=net_operating_income,
        other_income=other_income,
        other_expenses=other_expenses,
        net_other_income=net_other_income,
        net_income=add_maps(net_operating_income, net_other_income),
    )


DEFAULT_PERIOD_DAYS = 90
DEFAULT_PERIOD_LABEL = "Since 90 days ago"



@router.get(
    "/account-quickreport/{account_id}",
    response_model=AccountQuickReport,
)
def get_account_quickreport(
    account_id: int,
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD_LABEL,
    db: Session = DbSession,
) -> AccountQuickReport:
    """Generate the Account QuickReport for a specific account."""
    company = _get_company(db)
    window_start = _parse_iso(from_date)
    window_end = _parse_iso(to_date)

    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    # Get all accounts for name resolution
    all_accounts = (
        db.query(Account)
        .filter(Account.company_id == DEFAULT_COMPANY_ID)
        .all()
    )
    account_map: dict[int, Account] = {a.id: a for a in all_accounts}

    # Collect this account + all descendant account IDs
    target_ids = _collect_descendant_ids(account_id, all_accounts)

    # Find transactions where account_id matches OR transaction lines reference these accounts
    txn_via_account = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.account_id.in_(target_ids),
        )
        .all()
    )

    # Also find transactions via transaction lines
    line_txn_ids = (
        db.query(TransactionLine.transaction_id)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            TransactionLine.account_id.in_(target_ids),
        )
        .distinct()
        .all()
    )
    line_txn_id_set = {t[0] for t in line_txn_ids}

    # Fetch those transactions too
    extra_txns = []
    if line_txn_id_set:
        already = {t.id for t in txn_via_account}
        missing = line_txn_id_set - already
        if missing:
            extra_txns = (
                db.query(Transaction)
                .filter(Transaction.id.in_(missing))
                .all()
            )

    candidate_txns = txn_via_account + extra_txns

    # Transactions before the window contribute to each group's beginning balance
    def in_range(txn: Transaction) -> bool:
        if window_start and txn.txn_date < window_start:
            return False
        if window_end and txn.txn_date > window_end:
            return False
        return True

    in_window = [t for t in candidate_txns if in_range(t)]
    before_window = [
        t for t in candidate_txns if window_start and t.txn_date < window_start
    ]
    in_window.sort(key=lambda t: (t.txn_date, t.id))

    opening_by_account: dict[int, float] = {}
    for txn in before_window:
        acct_id = txn.account_id or account_id
        opening_by_account[acct_id] = opening_by_account.get(acct_id, 0.0) + txn.total

    # Build transaction rows
    txn_rows: list[QuickReportTransaction] = []
    grand_total = 0.0

    for txn in in_window:
        # Determine name (customer or vendor)
        name: str | None = txn.payee_name
        if not name and txn.customer:
            name = txn.customer.display_name
        if not name and txn.vendor:
            name = txn.vendor.display_name

        # Distribution account and its hierarchical name
        dist_account: str | None = None
        account_name_col: str | None = None
        if txn.account_id and txn.account_id in account_map:
            dist_acct = account_map[txn.account_id]
            dist_account = dist_acct.display_name or dist_acct.name
            account_name_col = _build_full_name(dist_acct, account_map)

        txn_rows.append(
            QuickReportTransaction(
                id=txn.id,
                distribution_account=dist_account,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                name=name,
                description=txn.memo,
                account_name=account_name_col,
                cleared="Uncleared",
                amount=txn.total,
            )
        )
        grand_total += txn.total

    # Build hierarchical groups based on account hierarchy
    account_name = _build_full_name(account, account_map)
    groups = _build_groups(
        account, account_map, txn_rows, in_window, opening_by_account
    )

    if window_start:
        since_date = datetime.strptime(window_start, "%Y-%m-%d").strftime("%B %d, %Y")
    else:
        since_date = "All Dates"

    return AccountQuickReport(
        title="Account QuickReport",
        company_name=company.name,
        account_name=account_name,
        account_id=account_id,
        since_date=since_date,
        from_date=window_start,
        to_date=window_end,
        report_period=report_period,
        groups=groups,
        total=grand_total,
    )


def _collect_descendant_ids(
    account_id: int, all_accounts: list[Account]
) -> set[int]:
    """Collect an account ID and all its descendant IDs."""
    ids = {account_id}
    changed = True
    while changed:
        changed = False
        for a in all_accounts:
            if a.parent_id in ids and a.id not in ids:
                ids.add(a.id)
                changed = True
    return ids


def _build_groups(
    root_account: Account,
    account_map: dict[int, Account],
    txn_rows: list[QuickReportTransaction],
    all_txns: list[Transaction],
    opening_by_account: dict[int, float],
) -> list[QuickReportGroup]:
    """Build hierarchical groups for the QuickReport, with running balances."""
    # Group transactions by their account_id
    txn_by_account: dict[int, list[tuple[QuickReportTransaction, Transaction]]] = {}
    for row, txn in zip(txn_rows, all_txns, strict=False):
        acct_id = txn.account_id or root_account.id
        txn_by_account.setdefault(acct_id, []).append((row, txn))

    # Build tree structure
    def build_group(acct: Account) -> QuickReportGroup | None:
        acct_name = acct.display_name or acct.name
        children_groups: list[QuickReportGroup] = []

        # Find child accounts
        child_accounts = [a for a in account_map.values() if a.parent_id == acct.id]
        child_accounts.sort(key=lambda a: (a.display_name or a.name).lower())

        for child in child_accounts:
            child_group = build_group(child)
            if child_group:
                children_groups.append(child_group)

        # Get direct transactions and walk the running balance forward
        direct_txns = txn_by_account.get(acct.id, [])
        beginning_balance = opening_by_account.get(acct.id, 0.0)
        running = beginning_balance
        direct_rows: list[QuickReportTransaction] = []
        for row, _ in direct_txns:
            running += row.amount
            direct_rows.append(row.model_copy(update={"balance": running}))
        direct_total = sum(r.amount for r in direct_rows)

        # Count all transactions (direct + children)
        children_total = sum(c.total for c in children_groups)
        children_count = sum(c.count for c in children_groups)
        total_count = len(direct_rows) + children_count

        if total_count == 0:
            return None

        return QuickReportGroup(
            name=acct_name,
            count=total_count,
            beginning_balance=beginning_balance,
            transactions=direct_rows,
            children=children_groups,
            total=direct_total + children_total,
        )

    group = build_group(root_account)
    return [group] if group else []


@router.get("/open-invoices", response_model=CustomerReport)
def get_open_invoices_report(
    as_of: str | None = None,
    report_period: str = "This year to date",
    customer_id: int | None = None,
    db: Session = DbSession,
) -> CustomerReport:
    """Unpaid invoices as of a date, grouped by customer."""
    company = _get_company(db)
    cutoff = _parse_iso(as_of) or date.today().isoformat()

    rows, amounts = open_invoice_rows(db, DEFAULT_COMPANY_ID, cutoff, customer_id)
    groups, total = build_customer_groups(
        db,
        DEFAULT_COMPANY_ID,
        rows,
        amounts,
        customer_id,
        lambda group, own: group.open_invoice_rows.extend(own),
    )

    return CustomerReport(
        title="Open Invoices Report",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        groups=groups,
        total=total,
    )


@router.get("/transaction-list-by-customer", response_model=CustomerReport)
def get_transaction_list_by_customer(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = "This year to date",
    customer_id: int | None = None,
    db: Session = DbSession,
) -> CustomerReport:
    """Every transaction in a window, grouped by customer."""
    company = _get_company(db)
    today = date.today()
    start = _parse_iso(from_date) or today.replace(month=1, day=1).isoformat()
    end = _parse_iso(to_date) or today.isoformat()

    rows, amounts = transaction_list_rows(
        db, DEFAULT_COMPANY_ID, start, end, customer_id
    )
    groups, total = build_customer_groups(
        db,
        DEFAULT_COMPANY_ID,
        rows,
        amounts,
        customer_id,
        lambda group, own: group.transaction_rows.extend(own),
    )

    return CustomerReport(
        title="Transaction List by Customer",
        company_name=company.name,
        period_label=format_period(start, end),
        report_period=report_period,
        from_date=start,
        to_date=end,
        groups=groups,
        total=total,
    )
