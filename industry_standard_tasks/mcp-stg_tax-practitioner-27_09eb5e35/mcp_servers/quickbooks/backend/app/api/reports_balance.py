"""Balance Sheet family and multi-column Profit and Loss report routes."""

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.schemas.report_balance import (
    BalanceSheetReport,
    DetailReport,
    PnlVariantReport,
    ReportColumn,
)
from app.services.balance_detail import balance_sheet_detail, profit_and_loss_detail
from app.services.balance_sheet import (
    AS_OF_KEY,
    build_tree,
    comparison_columns,
    format_as_of,
    out_of_balance,
    strip_accounts,
)
from app.services.pnl_variant import (
    CHANGE_KEY as PNL_CHANGE_KEY,
)
from app.services.pnl_variant import (
    PCT_CHANGE_KEY as PNL_PCT_CHANGE_KEY,
)
from app.services.pnl_variant import (
    PCT_INCOME_KEY,
    PERIOD_KEY,
    PRIOR_KEY,
    YTD_KEY,
    add_change_columns,
    add_percent_of_income,
    build_sections,
    combine,
    shift_year,
    year_start,
)
from app.services.profit_and_loss import period_label

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1
DEFAULT_AS_OF_PERIOD = "This year to date"
DEFAULT_PERIOD = "This year to date"
ACCRUAL = "Accrual"


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _parse_iso(value: str | None) -> str | None:
    """Return `value` if it is an ISO date, else None."""
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def _method(accounting_method: str) -> str:
    return "Cash" if accounting_method == "Cash" else ACCRUAL


def _window(from_date: str | None, to_date: str | None) -> tuple[str, str]:
    today = date.today()
    end = _parse_iso(to_date) or today.isoformat()
    start = _parse_iso(from_date) or today.replace(month=1, day=1).isoformat()
    return start, end


def _balance_sheet(
    db: Session,
    as_of: str | None,
    report_period: str,
    accounting_method: str,
    title: str,
    summary: bool,
) -> BalanceSheetReport:
    company = _get_company(db)
    cutoff = _parse_iso(as_of) or date.today().isoformat()
    method = _method(accounting_method)

    assets, liabilities = build_tree(
        db, DEFAULT_COMPANY_ID, {AS_OF_KEY: cutoff}, method
    )
    if summary:
        assets = strip_accounts(assets)
        liabilities = strip_accounts(liabilities)

    gap = out_of_balance(assets, liabilities, [AS_OF_KEY])
    return BalanceSheetReport(
        title=title,
        company_name=company.name,
        period_label=format_as_of(cutoff),
        as_of=cutoff,
        report_period=report_period,
        accounting_method=method,
        columns=[ReportColumn(key=AS_OF_KEY, label="Total")],
        assets=assets,
        liabilities_and_equity=liabilities,
        balanced=all(value == 0 for value in gap.values()),
        out_of_balance=gap,
    )


@router.get("/balance-sheet", response_model=BalanceSheetReport)
def get_balance_sheet(
    as_of: str | None = None,
    report_period: str = DEFAULT_AS_OF_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> BalanceSheetReport:
    """Assets, liabilities and equity as of a date."""
    return _balance_sheet(
        db, as_of, report_period, accounting_method, "Balance Sheet", summary=False
    )


@router.get("/balance-sheet-summary", response_model=BalanceSheetReport)
def get_balance_sheet_summary(
    as_of: str | None = None,
    report_period: str = DEFAULT_AS_OF_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> BalanceSheetReport:
    """The Balance Sheet outline without its individual accounts."""
    return _balance_sheet(
        db,
        as_of,
        report_period,
        accounting_method,
        "Balance Sheet Summary",
        summary=True,
    )


@router.get("/balance-sheet-comparison", response_model=BalanceSheetReport)
def get_balance_sheet_comparison(
    as_of: str | None = None,
    report_period: str = DEFAULT_AS_OF_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> BalanceSheetReport:
    """The Balance Sheet as of a date against the same date a year earlier."""
    company = _get_company(db)
    cutoff = _parse_iso(as_of) or date.today().isoformat()
    method = _method(accounting_method)

    cutoffs, columns = comparison_columns(cutoff)
    assets, liabilities = build_tree(db, DEFAULT_COMPANY_ID, cutoffs, method)

    gap = out_of_balance(assets, liabilities, list(cutoffs))
    return BalanceSheetReport(
        title="Balance Sheet Comparison",
        company_name=company.name,
        period_label=format_as_of(cutoff),
        as_of=cutoff,
        report_period=report_period,
        accounting_method=method,
        columns=columns,
        assets=assets,
        liabilities_and_equity=liabilities,
        balanced=all(value == 0 for value in gap.values()),
        out_of_balance=gap,
    )


@router.get("/balance-sheet-detail", response_model=DetailReport)
def get_balance_sheet_detail(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    db: Session = DbSession,
) -> DetailReport:
    """Every Balance Sheet account followed by its transactions for the period."""
    company = _get_company(db)
    start, end = _window(from_date, to_date)
    groups, total = balance_sheet_detail(db, DEFAULT_COMPANY_ID, start, end)
    return DetailReport(
        title="Balance Sheet Detail",
        company_name=company.name,
        period_label=period_label(start, end),
        from_date=start,
        to_date=end,
        report_period=report_period,
        accounting_method=ACCRUAL,
        groups=groups,
        total=total,
        total_label="TOTAL",
    )


@router.get("/profit-and-loss-detail", response_model=DetailReport)
def get_profit_and_loss_detail(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    db: Session = DbSession,
) -> DetailReport:
    """Every income and expense account followed by its transactions."""
    company = _get_company(db)
    start, end = _window(from_date, to_date)
    groups, net = profit_and_loss_detail(db, DEFAULT_COMPANY_ID, start, end)
    return DetailReport(
        title="Profit and Loss Detail",
        company_name=company.name,
        period_label=period_label(start, end),
        from_date=start,
        to_date=end,
        report_period=report_period,
        accounting_method=ACCRUAL,
        groups=groups,
        total=net,
        total_label="NET INCOME",
    )


def _variant(
    db: Session,
    title: str,
    start: str,
    end: str,
    report_period: str,
    method: str,
    columns: list[ReportColumn],
    windows: list[tuple[str, tuple[str, str]]],
    derive: str | None,
) -> PnlVariantReport:
    """Assemble one multi-column P&L, including its computed summary lines."""
    company = _get_company(db)
    sections = build_sections(db, DEFAULT_COMPANY_ID, method, windows)
    keys = [key for key, _ in windows]

    income = sections["Income"]
    cogs = sections["Cost of Goods Sold"]
    expenses = sections["Expenses"]
    other_income = sections["Other Income"]
    other_expenses = sections["Other Expenses"]

    gross_profit = combine(income.totals, cogs.totals, keys, -1)
    net_operating = combine(gross_profit, expenses.totals, keys, -1)
    net_other = combine(other_income.totals, other_expenses.totals, keys, -1)
    net_income = combine(net_operating, net_other, keys, 1)
    summaries = [gross_profit, net_operating, net_other, net_income]

    if derive == "change":
        add_change_columns(sections, summaries)
    elif derive == "percent":
        add_percent_of_income(sections, summaries)

    return PnlVariantReport(
        title=title,
        company_name=company.name,
        period_label=period_label(start, end),
        from_date=start,
        to_date=end,
        report_period=report_period,
        accounting_method=method,
        columns=columns,
        income=income,
        cost_of_goods_sold=cogs,
        gross_profit=gross_profit,
        expenses=expenses,
        net_operating_income=net_operating,
        other_income=other_income,
        other_expenses=other_expenses,
        net_other_income=net_other,
        net_income=net_income,
    )


def _range_label(start: str, end: str) -> str:
    return period_label(start, end)


@router.get("/profit-and-loss-comparison", response_model=PnlVariantReport)
def get_profit_and_loss_comparison(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> PnlVariantReport:
    """The period against the same period one year earlier, with the change."""
    start, end = _window(from_date, to_date)
    prior = (shift_year(start, -1), shift_year(end, -1))
    columns = [
        ReportColumn(key=PERIOD_KEY, label=_range_label(start, end)),
        ReportColumn(key=PRIOR_KEY, label=_range_label(*prior)),
        ReportColumn(key=PNL_CHANGE_KEY, label="$ Change"),
        ReportColumn(key=PNL_PCT_CHANGE_KEY, label="% Change", format="percent"),
    ]
    return _variant(
        db,
        "Profit and Loss Comparison",
        start,
        end,
        report_period,
        _method(accounting_method),
        columns,
        [(PERIOD_KEY, (start, end)), (PRIOR_KEY, prior)],
        derive="change",
    )


@router.get("/profit-and-loss-percent-of-income", response_model=PnlVariantReport)
def get_profit_and_loss_percent_of_income(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> PnlVariantReport:
    """Each line as an amount and as a share of total income."""
    start, end = _window(from_date, to_date)
    columns = [
        ReportColumn(key=PERIOD_KEY, label="Total"),
        ReportColumn(key=PCT_INCOME_KEY, label="% of Income", format="percent"),
    ]
    return _variant(
        db,
        "Profit and Loss as % of total income",
        start,
        end,
        report_period,
        _method(accounting_method),
        columns,
        [(PERIOD_KEY, (start, end))],
        derive="percent",
    )


@router.get("/profit-and-loss-ytd-comparison", response_model=PnlVariantReport)
def get_profit_and_loss_ytd_comparison(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> PnlVariantReport:
    """The period beside the year-to-date figures ending on the same day."""
    start, end = _window(from_date, to_date)
    ytd = (year_start(end), end)
    columns = [
        ReportColumn(key=PERIOD_KEY, label=_range_label(start, end)),
        ReportColumn(key=YTD_KEY, label=_range_label(*ytd)),
    ]
    return _variant(
        db,
        "Profit and Loss year-to-date comparison",
        start,
        end,
        report_period,
        _method(accounting_method),
        columns,
        [(PERIOD_KEY, (start, end)), (YTD_KEY, ytd)],
        derive=None,
    )
