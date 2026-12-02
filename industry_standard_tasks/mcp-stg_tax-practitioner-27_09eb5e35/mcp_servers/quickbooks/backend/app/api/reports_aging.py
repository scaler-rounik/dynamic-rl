"""Receivables and payables report routes: aging, balances, collections."""

from datetime import date

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.models.customer import Customer
from app.models.vendor import Vendor
from app.schemas.report_aging import (
    AgingDetailReport,
    AgingSummaryReport,
    BalanceDetailGroup,
    BalanceDetailReport,
    BalanceSummaryReport,
)
from app.services.aging import (
    SUMMARY_BUCKET_LABELS,
    aging_buckets_by_owner,
    build_aging_detail_groups,
    build_customer_aging_nodes,
    build_customer_balance_nodes,
    build_customer_detail_groups,
    build_vendor_aging_nodes,
    build_vendor_balance_nodes,
    build_vendor_detail_groups,
    column_totals,
    customers_by_parent,
    detail_rows_by_owner,
    open_balances_by_owner,
    open_transactions,
    parse_iso,
    vendors_sorted,
)
from app.services.customer_reports import format_as_of

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1
DEFAULT_REPORT_PERIOD = "Today"

#: Every report here is a point-in-time view of unpaid invoices or bills.
INVOICE = "Invoice"
BILL = "Bill"


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _cutoff(as_of: str | None) -> str:
    return parse_iso(as_of) or date.today().isoformat()


def _customer_names(db: Session) -> dict[int, str]:
    rows = db.query(Customer).filter(Customer.company_id == DEFAULT_COMPANY_ID).all()
    return {c.id: c.display_name or "" for c in rows}


def _vendor_names(db: Session) -> dict[int, str]:
    rows = db.query(Vendor).filter(Vendor.company_id == DEFAULT_COMPANY_ID).all()
    return {v.id: v.display_name or "" for v in rows}


# --------------------------------------------------------------------------- #
# Aging summaries
# --------------------------------------------------------------------------- #


@router.get("/ar-aging-summary", response_model=AgingSummaryReport)
def get_ar_aging_summary(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> AgingSummaryReport:
    """Open invoice balances per customer, split into aging buckets."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, INVOICE, cutoff)
    buckets = aging_buckets_by_owner(txns, cutoff, "customer")
    rows = build_customer_aging_nodes(customers_by_parent(db, DEFAULT_COMPANY_ID), buckets)
    totals, grand_total = column_totals(rows)

    return AgingSummaryReport(
        title="A/R Aging Summary",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Customer",
        bucket_labels=SUMMARY_BUCKET_LABELS,
        rows=rows,
        totals=totals,
        total=grand_total,
    )


@router.get("/ap-aging-summary", response_model=AgingSummaryReport)
def get_ap_aging_summary(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> AgingSummaryReport:
    """Open bill balances per vendor, split into aging buckets."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, BILL, cutoff)
    buckets = aging_buckets_by_owner(txns, cutoff, "vendor")
    rows = build_vendor_aging_nodes(vendors_sorted(db, DEFAULT_COMPANY_ID), buckets)
    totals, grand_total = column_totals(rows)

    return AgingSummaryReport(
        title="A/P Aging Summary",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Vendor",
        bucket_labels=SUMMARY_BUCKET_LABELS,
        rows=rows,
        totals=totals,
        total=grand_total,
    )


# --------------------------------------------------------------------------- #
# Aging details
# --------------------------------------------------------------------------- #


@router.get("/ar-aging-detail", response_model=AgingDetailReport)
def get_ar_aging_detail(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> AgingDetailReport:
    """Every open invoice, grouped by the aging bucket it falls into."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, INVOICE, cutoff)
    groups, total = build_aging_detail_groups(
        txns, cutoff, _customer_names(db), "customer"
    )

    return AgingDetailReport(
        title="A/R Aging Detail",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Customer full name",
        groups=groups,
        total=total,
    )


@router.get("/ap-aging-detail", response_model=AgingDetailReport)
def get_ap_aging_detail(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> AgingDetailReport:
    """Every open bill, grouped by the aging bucket it falls into."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, BILL, cutoff)
    groups, total = build_aging_detail_groups(txns, cutoff, _vendor_names(db), "vendor")

    return AgingDetailReport(
        title="A/P Aging Detail",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Vendor display name",
        groups=groups,
        total=total,
    )


# --------------------------------------------------------------------------- #
# Balance summaries
# --------------------------------------------------------------------------- #


@router.get("/customer-balance-summary", response_model=BalanceSummaryReport)
def get_customer_balance_summary(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> BalanceSummaryReport:
    """Open receivable balance per customer, with sub-customers nested."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, INVOICE, cutoff)
    amounts = open_balances_by_owner(txns, "customer")
    rows = build_customer_balance_nodes(customers_by_parent(db, DEFAULT_COMPANY_ID), amounts)

    return BalanceSummaryReport(
        title="Customer Balance Summary",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Customer",
        rows=rows,
        total=round(sum(r.total for r in rows), 2),
    )


@router.get("/vendor-balance-summary", response_model=BalanceSummaryReport)
def get_vendor_balance_summary(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> BalanceSummaryReport:
    """Open payable balance per vendor."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, BILL, cutoff)
    amounts = open_balances_by_owner(txns, "vendor")
    rows = build_vendor_balance_nodes(vendors_sorted(db, DEFAULT_COMPANY_ID), amounts)

    return BalanceSummaryReport(
        title="Vendor Balance Summary",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Vendor",
        rows=rows,
        total=round(sum(r.total for r in rows), 2),
    )


# --------------------------------------------------------------------------- #
# Balance details
# --------------------------------------------------------------------------- #


@router.get("/customer-balance-detail", response_model=BalanceDetailReport)
def get_customer_balance_detail(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> BalanceDetailReport:
    """Every open invoice, grouped by customer."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, INVOICE, cutoff)
    rows = detail_rows_by_owner(txns, cutoff, "customer")
    groups, total = build_customer_detail_groups(
        customers_by_parent(db, DEFAULT_COMPANY_ID), rows
    )

    return BalanceDetailReport(
        title="Customer Balance Detail",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Customer",
        groups=groups,
        total=total,
    )


@router.get("/vendor-balance-detail", response_model=BalanceDetailReport)
def get_vendor_balance_detail(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> BalanceDetailReport:
    """Every open bill, grouped by vendor."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, BILL, cutoff)
    rows = detail_rows_by_owner(txns, cutoff, "vendor")
    groups, total = build_vendor_detail_groups(vendors_sorted(db, DEFAULT_COMPANY_ID), rows)

    return BalanceDetailReport(
        title="Vendor Balance Detail",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Vendor",
        groups=groups,
        total=total,
    )


@router.get("/unpaid-bills", response_model=BalanceDetailReport)
def get_unpaid_bills(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> BalanceDetailReport:
    """Unpaid bills as of a date, grouped by vendor, showing days past due."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, BILL, cutoff)
    rows = detail_rows_by_owner(txns, cutoff, "vendor")
    groups, total = build_vendor_detail_groups(vendors_sorted(db, DEFAULT_COMPANY_ID), rows)

    return BalanceDetailReport(
        title="Unpaid Bills",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Vendor",
        groups=groups,
        total=total,
    )


def _overdue_only(groups: list[BalanceDetailGroup]) -> list[BalanceDetailGroup]:
    """Drop rows that are not yet due, then drop groups left with nothing."""
    kept: list[BalanceDetailGroup] = []
    for group in groups:
        rows = [row for row in group.rows if row.past_due > 0]
        children = _overdue_only(group.children)
        if not rows and not children:
            continue
        subtotal = round(sum(r.open_balance for r in rows), 2)
        kept.append(
            group.model_copy(
                update={
                    "rows": rows,
                    "children": children,
                    "count": len(rows) + sum(c.count for c in children),
                    "subtotal": subtotal,
                    "total": round(subtotal + sum(c.total for c in children), 2),
                }
            )
        )
    return kept


@router.get("/collections", response_model=BalanceDetailReport)
def get_collections_report(
    as_of: str | None = None,
    report_period: str = DEFAULT_REPORT_PERIOD,
    db: Session = DbSession,
) -> BalanceDetailReport:
    """Overdue invoices grouped by customer, with the customer's phone number."""
    company = _get_company(db)
    cutoff = _cutoff(as_of)

    txns = open_transactions(db, DEFAULT_COMPANY_ID, INVOICE, cutoff)
    rows = detail_rows_by_owner(txns, cutoff, "customer")
    groups, _ = build_customer_detail_groups(
        customers_by_parent(db, DEFAULT_COMPANY_ID), rows
    )
    overdue = _overdue_only(groups)

    return BalanceDetailReport(
        title="Collections Report",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        report_period=report_period,
        as_of=cutoff,
        name_label="Customer",
        groups=overdue,
        total=round(sum(g.total for g in overdue), 2),
    )
