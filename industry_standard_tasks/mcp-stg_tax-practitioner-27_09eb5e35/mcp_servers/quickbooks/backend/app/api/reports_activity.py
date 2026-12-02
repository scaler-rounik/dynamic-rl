"""
Sales, expense and accountant report routes.

Every endpoint returns the shared `ActivityReport` envelope so one frontend
renderer can draw them all, and every one takes the same `Window` dependency
(`from_date`, `to_date`, `report_period`). See `app.services.activity_reports`
for the data rules — in particular why the accountant reports are built from
register activity rather than transaction lines.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.schemas.report_activity import ActivityReport, ActivityRow
from app.services.activity_report_rows import (
    PartyIndex,
    applied_payment_rows,
    dated_transaction_rows,
    latest_txn_date,
    line_split_map,
    purchase_line_rows,
    sales_line_rows,
)
from app.services.activity_reports import (
    BILL_PAYMENT_TYPES,
    CHECK_TYPES,
    DEFAULT_COMPANY_ID,
    DEPOSIT_REGISTER_TYPES,
    PURCHASE_TYPES,
    SALES_TYPES,
    AccountIndex,
    Window,
    build_groups,
    cleared_flag,
    customer_names,
    document_register_map,
    document_registers_in,
    estimate_details,
    flat_report,
    grouped_report,
    inventory_unit_costs,
    item_names,
    ledger_postings,
    line_customer_map,
    posting_flag,
    posting_row,
    postings_by_account,
    purchase_line_map,
    register_type_map,
    sale_line_map,
    shift_days,
    transactions_in,
    txn_account,
    txn_party,
    vendor_1099_flags,
    vendor_names,
    yes_no,
)

router = APIRouter(prefix="/reports", tags=["reports"])

WindowDep = Depends(Window)
RECENT_DAYS = 30


def _round(value: float) -> float:
    return round(value, 2)


def _by_name(row: ActivityRow) -> tuple[str, str]:
    """Group key for the customer- and vendor-grouped reports."""
    return (row.name or "", row.name or "")


def _by_product(row: ActivityRow) -> tuple[str, str]:
    return (row.product_service or "", row.product_service or "")


def _sort_by_group(rows: list[ActivityRow], field: str = "name") -> None:
    rows.sort(
        key=lambda r: ((getattr(r, field) or "").lower(), r.txn_date or "", r.id)
    )


# ==========================================================================
# Sales and customers
# ==========================================================================


@router.get("/sales-by-customer-summary", response_model=ActivityReport)
def sales_by_customer_summary(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Total posted sales per customer."""
    customers = customer_names(db, DEFAULT_COMPANY_ID)

    totals: dict[str, float] = {}
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end, SALES_TYPES):
        name = customers.get(txn.customer_id) if txn.customer_id else txn.payee_name
        if not name:
            continue
        totals[name] = totals.get(name, 0.0) + (txn.total or 0.0)

    rows = [
        ActivityRow(id=f"cust-{name}", name=name, amount=_round(amount))
        for name, amount in sorted(totals.items(), key=lambda kv: kv[0].lower())
    ]
    return flat_report("Sales by Customer Summary", db, w, rows)


@router.get("/sales-by-customer-detail", response_model=ActivityReport)
def sales_by_customer_detail(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Every posted sales line, grouped by customer."""
    customers = customer_names(db, DEFAULT_COMPANY_ID)
    lines = sale_line_map(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = []
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end, SALES_TYPES):
        name = customers.get(txn.customer_id) if txn.customer_id else txn.payee_name
        if not name:
            continue
        # Transactions with no stored lines still report their own total.
        fallback = ActivityRow(
            id=f"txn-{txn.id}", amount=_round(txn.total or 0.0), memo=txn.memo
        )
        for line in lines.get(txn.id) or [fallback]:
            rows.append(
                line.model_copy(
                    update={
                        "id": f"{name}-{line.id}",
                        "txn_id": txn.id,
                        "txn_date": txn.txn_date,
                        "txn_type": txn.txn_type,
                        "txn_number": txn.txn_number,
                        "name": name,
                    }
                )
            )

    _sort_by_group(rows)
    groups = build_groups(rows, _by_name, running_balance=True)
    return grouped_report("Sales by Customer Detail", db, w, groups)


@router.get("/sales-by-product-summary", response_model=ActivityReport)
def sales_by_product_summary(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """
    Quantity and revenue per product or service, with its profitability.

    Cost of goods sold is the quantity sold at the item's unit cost, so it is
    reported for inventory items only — see `inventory_unit_costs`. Everything
    downstream of it (average cost, gross margin, margin %) is left blank for
    an item that books no cost rather than reported as a full margin.
    """
    unit_costs = inventory_unit_costs(db, DEFAULT_COMPANY_ID)

    quantities: dict[str, float] = {}
    amounts: dict[str, float] = {}
    for line in sales_line_rows(db, w):
        key = line.product_service or ""
        if not key:
            continue
        quantities[key] = quantities.get(key, 0.0) + (line.quantity or 0.0)
        amounts[key] = amounts.get(key, 0.0) + (line.amount or 0.0)

    grand = sum(amounts.values())
    rows: list[ActivityRow] = []
    for name in sorted(amounts, key=str.lower):
        quantity, amount = quantities[name], amounts[name]
        unit_cost = unit_costs.get(name)
        cogs = _round(quantity * unit_cost) if unit_cost is not None else None
        rows.append(
            ActivityRow(
                id=f"item-{name}",
                product_service=name,
                quantity=_round(quantity),
                amount=_round(amount),
                percent=_round(amount / grand * 100) if grand else None,
                avg_price=_round(amount / quantity) if quantity else None,
                cogs=cogs,
                avg_cogs=unit_cost,
                gross_margin=_round(amount - cogs) if cogs is not None else None,
                gross_margin_percent=(
                    _round((amount - cogs) / amount * 100)
                    if cogs is not None and amount
                    else None
                ),
            )
        )
    return flat_report(
        "Sales by Product/Service Summary",
        db,
        w,
        rows,
        total_fields=("quantity", "amount", "percent", "cogs", "gross_margin"),
    )


@router.get("/sales-by-product-detail", response_model=ActivityReport)
def sales_by_product_detail(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Every sales line, grouped by the product or service sold."""
    rows = [r for r in sales_line_rows(db, w) if r.product_service]
    _sort_by_group(rows, "product_service")
    groups = build_groups(
        rows, _by_product, total_fields=("quantity", "amount"), running_balance=True
    )
    return grouped_report(
        "Sales by Product/Service Detail",
        db,
        w,
        groups,
        total_fields=("quantity", "amount"),
    )


@router.get("/income-by-customer-summary", response_model=ActivityReport)
def income_by_customer_summary(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Income, billable costs and the resulting margin per customer."""
    customers = customer_names(db, DEFAULT_COMPANY_ID)
    purchase_lines = purchase_line_map(db, DEFAULT_COMPANY_ID, item_names(db, DEFAULT_COMPANY_ID))
    line_customers = line_customer_map(db, DEFAULT_COMPANY_ID)

    income: dict[str, float] = {}
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end, SALES_TYPES):
        name = customers.get(txn.customer_id) if txn.customer_id else txn.payee_name
        if name:
            income[name] = income.get(name, 0.0) + (txn.total or 0.0)

    # Costs reach a customer only through lines explicitly assigned to one.
    expenses: dict[str, float] = {}
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end, PURCHASE_TYPES):
        for line in purchase_lines.get(txn.id, []):
            customer_id, customer_name = line_customers.get(
                int(line.id.split("-")[-1]), (None, None)
            )
            name = customers.get(customer_id) if customer_id else customer_name
            if name:
                expenses[name] = expenses.get(name, 0.0) + (line.amount or 0.0)

    rows = [
        ActivityRow(
            id=f"inc-{name}",
            name=name,
            income=_round(income.get(name, 0.0)),
            expenses=_round(expenses.get(name, 0.0)),
            net_income=_round(income.get(name, 0.0) - expenses.get(name, 0.0)),
        )
        for name in sorted(set(income) | set(expenses), key=str.lower)
    ]
    return flat_report(
        "Income by Customer Summary",
        db,
        w,
        rows,
        total_fields=("income", "expenses", "net_income"),
    )


@router.get("/estimates-by-customer", response_model=ActivityReport)
def estimates_by_customer(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """
    One row per estimate, grouped by the customer it was quoted to.

    QBO reports estimates as documents rather than lines, so the row carries
    the estimate's own status, expiry and acceptance rather than an item.
    """
    customers = customer_names(db, DEFAULT_COMPANY_ID)
    estimates = estimate_details(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = []
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end, ["Estimate"]):
        name = customers.get(txn.customer_id) if txn.customer_id else txn.payee_name
        if not name:
            continue
        estimate = estimates.get(txn.id)
        rows.append(
            ActivityRow(
                id=f"est-{txn.id}",
                txn_id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=(estimate.estimate_number if estimate else None)
                or txn.txn_number,
                due_date=(estimate.expiration_date if estimate else None)
                or txn.due_date,
                status=(estimate.status if estimate else None) or txn.status,
                accepted_on=estimate.accepted_date if estimate else None,
                accepted_by=estimate.accepted_by if estimate else None,
                name=name,
                memo=txn.memo,
                amount=_round(txn.total or 0.0),
            )
        )

    _sort_by_group(rows)
    return grouped_report(
        "Estimates by Customer", db, w, build_groups(rows, _by_name)
    )


@router.get("/deposit-detail", response_model=ActivityReport)
def deposit_detail(w: Window = WindowDep, db: Session = DbSession) -> ActivityReport:
    """
    Money landing in a bank or undeposited-funds register.

    QBO shows the customer and the vendor in columns of their own, so the
    register's payee is resolved against both name lists — see `PartyIndex`.
    """
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    parties = PartyIndex(db, DEFAULT_COMPANY_ID)
    by_id = {t.id: t for t in transactions_in(db, DEFAULT_COMPANY_ID, None, None)}

    rows: list[ActivityRow] = []
    for reg in document_registers_in(db, DEFAULT_COMPANY_ID, w.start, w.end):
        if (reg.deposit or 0.0) <= 0 or index.types.get(
            reg.account_id
        ) not in DEPOSIT_REGISTER_TYPES:
            continue
        txn = by_id.get(reg.transaction_id) if reg.transaction_id else None
        customer, vendor = parties.split(txn, reg.payee)
        rows.append(
            ActivityRow(
                id=f"dep-{reg.id}",
                txn_id=reg.transaction_id,
                txn_date=reg.txn_date,
                txn_type=reg.txn_type,
                txn_number=reg.ref_no,
                name=reg.payee,
                customer=customer,
                vendor=vendor,
                memo=reg.memo,
                account=index.full_names.get(reg.account_id),
                cleared=cleared_flag(reg.is_reconciled),
                amount=_round(reg.deposit or 0.0),
            )
        )
    return flat_report("Deposit Detail", db, w, rows)


@router.get("/invoices-and-received-payments", response_model=ActivityReport)
def invoices_and_received_payments(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Each invoice with the payments applied against it, grouped by customer."""
    rows = applied_payment_rows(
        db,
        w,
        frozenset({"Invoice"}),
        frozenset({"Payment"}),
        customer_names(db, DEFAULT_COMPANY_ID),
        "customer_id",
    )
    _sort_by_group(rows)
    return grouped_report(
        "Invoices and Received Payments", db, w, build_groups(rows, _by_name)
    )


# ==========================================================================
# Expenses and vendors
# ==========================================================================


@router.get("/expenses-by-vendor-summary", response_model=ActivityReport)
def expenses_by_vendor_summary(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Total purchases per vendor."""
    vendors = vendor_names(db, DEFAULT_COMPANY_ID)
    reg_types = register_type_map(db, DEFAULT_COMPANY_ID)

    totals: dict[str, float] = {}
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end):
        if reg_types.get(txn.id, txn.txn_type) not in PURCHASE_TYPES:
            continue
        name = vendors.get(txn.vendor_id) if txn.vendor_id else txn.payee_name
        if not name:
            continue
        totals[name] = totals.get(name, 0.0) + (txn.total or 0.0)

    rows = [
        ActivityRow(id=f"vend-{name}", name=name, amount=_round(amount))
        for name, amount in sorted(totals.items(), key=lambda kv: kv[0].lower())
    ]
    return flat_report("Expenses by Vendor Summary", db, w, rows)


@router.get("/transaction-list-by-vendor", response_model=ActivityReport)
def transaction_list_by_vendor(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """
    Every vendor-facing transaction in the window, grouped by vendor.

    The account column is the account the transaction itself sits on — the
    register it was entered against, or the control account its type implies —
    while the item split account is where its lines distribute to.
    """
    vendors = vendor_names(db, DEFAULT_COMPANY_ID)
    known = {name.lower(): name for name in vendors.values()}
    flags_1099 = vendor_1099_flags(db, DEFAULT_COMPANY_ID)
    by_display_name = {v.lower(): k for k, v in vendors.items()}
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    registers = document_register_map(db, DEFAULT_COMPANY_ID)
    splits = line_split_map(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = []
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end):
        name = vendors.get(txn.vendor_id) if txn.vendor_id else None
        # Cards and cash purchases carry only a payee string, not a vendor id.
        if not name and txn.payee_name:
            name = known.get(txn.payee_name.lower())
        if not name:
            continue
        reg = registers.get(txn.id)
        kind = reg.txn_type if reg else txn.txn_type
        vendor_id = txn.vendor_id or by_display_name.get(name.lower())
        rows.append(
            ActivityRow(
                id=f"tlv-{txn.id}",
                txn_id=txn.id,
                txn_date=txn.txn_date,
                txn_type=kind,
                txn_number=txn.txn_number,
                name=name,
                track_1099=yes_no(bool(vendor_id and flags_1099.get(vendor_id))),
                posting=posting_flag(kind),
                memo=txn.memo,
                account=(index.name_of(reg.account_id) if reg else None)
                or txn_account(txn, index),
                split=splits.get(txn.id) or txn.category,
                amount=_round(txn.total or 0.0),
            )
        )

    _sort_by_group(rows)
    return grouped_report(
        "Transaction List by Vendor", db, w, build_groups(rows, _by_name)
    )


@router.get("/purchases-by-vendor-detail", response_model=ActivityReport)
def purchases_by_vendor_detail(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Every purchase line, grouped by vendor."""
    rows = purchase_line_rows(db, w)
    _sort_by_group(rows)
    groups = build_groups(rows, _by_name, running_balance=True)
    return grouped_report("Purchases by Vendor Detail", db, w, groups)


@router.get("/purchases-by-product-detail", response_model=ActivityReport)
def purchases_by_product_detail(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Purchase lines that name a product or service, grouped by that item."""
    rows = [r for r in purchase_line_rows(db, w) if r.product_service]
    _sort_by_group(rows, "product_service")
    groups = build_groups(
        rows, _by_product, total_fields=("quantity", "amount"), running_balance=True
    )
    return grouped_report(
        "Purchases by Product/Service Detail",
        db,
        w,
        groups,
        total_fields=("quantity", "amount"),
    )


@router.get("/check-detail", response_model=ActivityReport)
def check_detail(w: Window = WindowDep, db: Session = DbSession) -> ActivityReport:
    """Cheques written, from both the registers and the transaction list."""
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    vendors = vendor_names(db, DEFAULT_COMPANY_ID)
    customers = customer_names(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = [
        ActivityRow(
            id=f"chk-r{reg.id}",
            txn_id=reg.transaction_id,
            txn_date=reg.txn_date,
            txn_type=reg.txn_type,
            txn_number=reg.ref_no,
            name=reg.payee,
            memo=reg.memo,
            account=reg.account_name,
            cleared=cleared_flag(reg.is_reconciled),
            amount=_round(reg.payment or reg.deposit or 0.0),
        )
        for reg in document_registers_in(db, DEFAULT_COMPANY_ID, w.start, w.end)
        if reg.txn_type in CHECK_TYPES
    ]
    # Cheques recorded only as transactions have no register row of their own.
    covered = {r.txn_id for r in rows}
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end, CHECK_TYPES):
        if txn.id in covered:
            continue
        rows.append(
            ActivityRow(
                id=f"chk-t{txn.id}",
                txn_id=txn.id,
                txn_date=txn.txn_date,
                txn_type=txn.txn_type,
                txn_number=txn.txn_number,
                name=txn_party(txn, customers, vendors),
                memo=txn.memo,
                account=txn_account(txn, index),
                amount=_round(txn.total or 0.0),
            )
        )

    rows.sort(key=lambda r: (r.txn_date or "", r.id))
    return flat_report("Check Detail", db, w, rows)


@router.get("/bill-payment-list", response_model=ActivityReport)
def bill_payment_list(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Every payment made against a bill."""
    vendors = vendor_names(db, DEFAULT_COMPANY_ID)
    reg_types = register_type_map(db, DEFAULT_COMPANY_ID)

    rows: list[ActivityRow] = []
    for txn in transactions_in(db, DEFAULT_COMPANY_ID, w.start, w.end):
        kind = reg_types.get(txn.id, txn.txn_type)
        if kind not in BILL_PAYMENT_TYPES:
            continue
        rows.append(
            ActivityRow(
                id=f"bp-{txn.id}",
                txn_id=txn.id,
                txn_date=txn.txn_date,
                txn_type=kind,
                txn_number=txn.txn_number,
                name=vendors.get(txn.vendor_id) if txn.vendor_id else txn.payee_name,
                memo=txn.memo,
                amount=_round(txn.total or 0.0),
            )
        )
    return flat_report("Bill Payment List", db, w, rows)


@router.get("/bills-and-applied-payments", response_model=ActivityReport)
def bills_and_applied_payments(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Each bill with the payments applied against it, grouped by vendor."""
    rows = applied_payment_rows(
        db,
        w,
        frozenset({"Bill"}),
        BILL_PAYMENT_TYPES,
        vendor_names(db, DEFAULT_COMPANY_ID),
        "vendor_id",
    )
    _sort_by_group(rows)
    return grouped_report(
        "Bills and Applied Payments", db, w, build_groups(rows, _by_name)
    )


# ==========================================================================
# For my accountant
# ==========================================================================


@router.get("/journal", response_model=ActivityReport)
def journal(w: Window = WindowDep, db: Session = DbSession) -> ActivityReport:
    """Register activity as debits and credits, grouped by transaction."""
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    postings = ledger_postings(db, DEFAULT_COMPANY_ID, w.start, w.end, index)
    rows = [posting_row(f"jnl-{i}", p) for i, p in enumerate(postings)]

    def key(row: ActivityRow) -> tuple[str, str]:
        label = row.txn_type or ""
        if row.txn_number:
            label = f"{label} {row.txn_number}".strip()
        return (f"{row.txn_id}", label)

    groups = build_groups(rows, key, total_fields=("debit", "credit"))
    return grouped_report(
        "Journal", db, w, groups, total_fields=("debit", "credit")
    )


@router.get("/transaction-list-by-date", response_model=ActivityReport)
def transaction_list_by_date(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Every transaction in the window, oldest first."""
    return flat_report(
        "Transaction List by Date", db, w, dated_transaction_rows(db, w)
    )


@router.get("/recent-transactions", response_model=ActivityReport)
def recent_transactions(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """The last thirty days of activity, anchored on the newest transaction."""
    end = w.end or latest_txn_date(db)
    recent = Window(
        from_date=w.start or shift_days(end, -(RECENT_DAYS - 1)),
        to_date=end,
        report_period=w.report_period,
    )
    return flat_report(
        "Recent Transactions", db, recent, dated_transaction_rows(db, recent)
    )


@router.get("/transaction-detail-by-account", response_model=ActivityReport)
def transaction_detail_by_account(
    w: Window = WindowDep, db: Session = DbSession
) -> ActivityReport:
    """Register postings grouped by the account they land on."""
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    postings = sorted(
        ledger_postings(db, DEFAULT_COMPANY_ID, w.start, w.end, index),
        key=lambda p: (index.sort_key(p.account_id), p.txn_date),
    )
    groups = postings_by_account(postings, "tda")
    return grouped_report("Transaction Detail by Account", db, w, groups)


@router.get("/trial-balance", response_model=ActivityReport)
def trial_balance(w: Window = WindowDep, db: Session = DbSession) -> ActivityReport:
    """
    Net debit or credit per account over the window.

    Built from register activity only — transactions with no register row
    carry no direction, so they are not represented. Accounts whose movement
    nets to zero are omitted.
    """
    index = AccountIndex(db, DEFAULT_COMPANY_ID)

    net: dict[int, float] = {}
    for posting in ledger_postings(db, DEFAULT_COMPANY_ID, w.start, w.end, index):
        net[posting.account_id] = net.get(posting.account_id, 0.0) + posting.signed

    rows: list[ActivityRow] = []
    for account_id in sorted(net, key=index.sort_key):
        balance = _round(net[account_id])
        if balance == 0:
            continue
        rows.append(
            ActivityRow(
                id=f"tb-{account_id}",
                account=index.full_names.get(account_id),
                debit=balance if balance > 0 else None,
                credit=-balance if balance < 0 else None,
            )
        )
    return flat_report(
        "Trial Balance", db, w, rows, total_fields=("debit", "credit")
    )


@router.get("/general-ledger", response_model=ActivityReport)
def general_ledger(w: Window = WindowDep, db: Session = DbSession) -> ActivityReport:
    """Register postings per account, carrying a running balance."""
    index = AccountIndex(db, DEFAULT_COMPANY_ID)
    postings = sorted(
        ledger_postings(db, DEFAULT_COMPANY_ID, w.start, w.end, index),
        key=lambda p: (index.sort_key(p.account_id), p.txn_date),
    )
    groups = postings_by_account(postings, "gl")
    return grouped_report("General Ledger", db, w, groups)
