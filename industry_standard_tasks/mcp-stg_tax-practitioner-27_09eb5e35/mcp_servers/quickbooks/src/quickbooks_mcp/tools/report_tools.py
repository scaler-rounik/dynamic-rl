"""Reports (Reports > Standard reports) and the audit log.

One tool runs any report of the catalogue: it resolves the report period the way the report page's period
picker does (against the workspace date), sends the same query the report page sends, drops empty cells
and pages long reports by their detail rows, so that one page stays compact however much the books hold.
"""

from __future__ import annotations

import calendar
import json
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import store
from quickbooks_mcp.tools._common import read_only

# report key -> (route under /api/reports, kind). Kinds: "window" (from / to dates), "as_of" (one date), "list" (none).
REPORTS: dict[str, tuple[str, str]] = {
    "profit_and_loss": ("/profit-and-loss", "window"),
    "profit_and_loss_detail": ("/profit-and-loss-detail", "window"),
    "profit_and_loss_comparison": ("/profit-and-loss-comparison", "window"),
    "profit_and_loss_percent_of_income": ("/profit-and-loss-percent-of-income", "window"),
    "profit_and_loss_ytd_comparison": ("/profit-and-loss-ytd-comparison", "window"),
    "balance_sheet": ("/balance-sheet", "as_of"),
    "balance_sheet_summary": ("/balance-sheet-summary", "as_of"),
    "balance_sheet_comparison": ("/balance-sheet-comparison", "as_of"),
    "balance_sheet_detail": ("/balance-sheet-detail", "window"),
    "cash_flow": ("/cash-flow", "window"),
    "trial_balance": ("/trial-balance", "window"),
    "general_ledger": ("/general-ledger", "window"),
    "journal": ("/journal", "window"),
    "transaction_list_by_date": ("/transaction-list-by-date", "window"),
    "transaction_detail_by_account": ("/transaction-detail-by-account", "window"),
    "recent_transactions": ("/recent-transactions", "window"),
    "account_quickreport": ("/account-quickreport/{account_id}", "window"),
    "ar_aging_summary": ("/ar-aging-summary", "as_of"),
    "ar_aging_detail": ("/ar-aging-detail", "as_of"),
    "ap_aging_summary": ("/ap-aging-summary", "as_of"),
    "ap_aging_detail": ("/ap-aging-detail", "as_of"),
    "customer_balance_summary": ("/customer-balance-summary", "as_of"),
    "customer_balance_detail": ("/customer-balance-detail", "as_of"),
    "vendor_balance_summary": ("/vendor-balance-summary", "as_of"),
    "vendor_balance_detail": ("/vendor-balance-detail", "as_of"),
    "open_invoices": ("/open-invoices", "as_of"),
    "unpaid_bills": ("/unpaid-bills", "as_of"),
    "collections": ("/collections", "as_of"),
    "invoice_list": ("/invoice-list", "window"),
    "invoices_and_received_payments": ("/invoices-and-received-payments", "window"),
    "transaction_list_by_customer": ("/transaction-list-by-customer", "window"),
    "sales_by_customer_summary": ("/sales-by-customer-summary", "window"),
    "sales_by_customer_detail": ("/sales-by-customer-detail", "window"),
    "sales_by_product_summary": ("/sales-by-product-summary", "window"),
    "sales_by_product_detail": ("/sales-by-product-detail", "window"),
    "income_by_customer_summary": ("/income-by-customer-summary", "window"),
    "estimates_by_customer": ("/estimates-by-customer", "window"),
    "deposit_detail": ("/deposit-detail", "window"),
    "unbilled_charges": ("/unbilled-charges", "window"),
    "time_activities_by_customer": ("/time-activities-by-customer", "window"),
    "unbilled_time": ("/unbilled-time", "window"),
    "expenses_by_vendor_summary": ("/expenses-by-vendor-summary", "window"),
    "transaction_list_by_vendor": ("/transaction-list-by-vendor", "window"),
    "purchases_by_vendor_detail": ("/purchases-by-vendor-detail", "window"),
    "purchases_by_product_detail": ("/purchases-by-product-detail", "window"),
    "check_detail": ("/check-detail", "window"),
    "bill_payment_list": ("/bill-payment-list", "window"),
    "bills_and_applied_payments": ("/bills-and-applied-payments", "window"),
    "account_list": ("/account-list", "list"),
    "customer_contact_list": ("/customer-contact-list", "list"),
    "vendor_contact_list": ("/vendor-contact-list", "list"),
    "product_service_list": ("/product-service-list", "list"),
    "terms_list": ("/terms-list", "list"),
    "payment_method_list": ("/payment-method-list", "list"),
    "reconciliation": ("/reconciliation", "special"),
}
_CUSTOMER_REPORTS = {"open_invoices", "transaction_list_by_customer", "time_activities_by_customer", "unbilled_time"}
_METHOD_REPORTS = {"profit_and_loss", "profit_and_loss_comparison", "profit_and_loss_percent_of_income",
                   "profit_and_loss_ytd_comparison", "balance_sheet", "balance_sheet_summary", "balance_sheet_comparison",
                   "cash_flow", "sales_by_customer_summary"}

PERIODS = ("All Dates", "Today", "Yesterday", "This week", "This week to date", "This month", "This month to date",
           "This quarter", "This quarter to date", "This year", "This year to date", "This year to last month",
           "Last week", "Last month", "Last quarter", "Last year", "Last year to date", "Last 6 months", "Last 7 days",
           "Last 30 days", "Last 90 days", "Last 12 months", "Since 30 days ago", "Since 60 days ago",
           "Since 90 days ago", "Since 365 days ago", "Next month", "Next quarter", "Next year")


def _month_start(d: date, offset: int = 0) -> date:
    total = d.year * 12 + d.month - 1 + offset
    return date(total // 12, total % 12 + 1, 1)


def _month_end(d: date, offset: int = 0) -> date:
    start = _month_start(d, offset)
    return start.replace(day=calendar.monthrange(start.year, start.month)[1])


def _quarter_start(d: date, offset: int = 0) -> date:
    return _month_start(date(d.year, (d.month - 1) // 3 * 3 + 1, 1), offset * 3)


def _add_months(d: date, months: int) -> date:
    start = _month_start(d, months)
    return start.replace(day=min(d.day, calendar.monthrange(start.year, start.month)[1]))


def resolve_period(label: str, today: date) -> tuple[date | None, date | None]:
    """The report period picker's window for a period label (reportPeriods.ts), against the workspace date."""
    week_start = today - timedelta(days=(today.weekday() + 1) % 7)  # Sunday
    table: dict[str, tuple[date | None, date | None]] = {
        "All Dates": (None, None),
        "Today": (today, today),
        "Yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
        "This week": (week_start, week_start + timedelta(days=6)),
        "This week to date": (week_start, today),
        "This month": (_month_start(today), _month_end(today)),
        "This month to date": (_month_start(today), today),
        "This quarter": (_quarter_start(today), _quarter_start(today, 1) - timedelta(days=1)),
        "This quarter to date": (_quarter_start(today), today),
        "This year": (date(today.year, 1, 1), date(today.year, 12, 31)),
        "This year to date": (date(today.year, 1, 1), today),
        "This year to last month": (date(today.year, 1, 1), _month_end(today, -1)),
        "Last week": (week_start - timedelta(days=7), week_start - timedelta(days=1)),
        "Last month": (_month_start(today, -1), _month_end(today, -1)),
        "Last quarter": (_quarter_start(today, -1), _quarter_start(today) - timedelta(days=1)),
        "Last year": (date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)),
        "Last year to date": (date(today.year - 1, 1, 1), _add_months(today, -12)),
        "Last 6 months": (_month_start(today, -6), _month_end(today, -1)),
        "Last 7 days": (today - timedelta(days=6), today),
        "Last 30 days": (today - timedelta(days=29), today),
        "Last 90 days": (today - timedelta(days=89), today),
        "Last 12 months": (_add_months(today, -12), today),
        "Since 30 days ago": (today - timedelta(days=30), None),
        "Since 60 days ago": (today - timedelta(days=60), None),
        "Since 90 days ago": (today - timedelta(days=90), None),
        "Since 365 days ago": (today - timedelta(days=365), None),
        "Next month": (_month_start(today, 1), _month_end(today, 1)),
        "Next quarter": (_quarter_start(today, 1), _quarter_start(today, 2) - timedelta(days=1)),
        "Next year": (date(today.year + 1, 1, 1), date(today.year + 1, 12, 31)),
    }
    return table[label]


def _strip(value: Any) -> Any:
    """Drop null cells (report rows carry dozens of empty columns)."""
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


# ── paging a long report by its detail rows ──────────────────────────────
# The lists that hold a report's rows, at any depth (groups of accounts, accounts of transactions, sections of
# lines, ...). Any other list (column headings, bucket labels, a row's bucket amounts) is a field of its row.
_ROW_LISTS = ("groups", "accounts", "sections", "details", "additional", "rows", "children", "transactions", "entries",
              "items", "lines", "open_invoice_rows", "transaction_rows", "time_rows")
PAGE_CHARS = 30_000     # a page stops adding detail rows at about this many characters (some 8K tokens)
DEFAULT_ROWS = 200
MAX_ROWS = 500


def _row_lists(node: dict[str, Any]) -> list[str]:
    return [key for key in _ROW_LISTS
            if isinstance(node.get(key), list) and node[key] and all(isinstance(row, dict) for row in node[key])]


def _detail_rows(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The report's detail rows (rows holding no rows of their own), in the order the report page shows them."""
    for key in _row_lists(node):
        for row in node[key]:
            if _row_lists(row):
                yield from _detail_rows(row)
            else:
                yield row


def _cut(node: dict[str, Any], keep: set[int]) -> tuple[dict[str, Any], int, int]:
    """``node`` with only the detail rows in ``keep`` (by identity), and how many it holds and keeps.

    A group, account or section keeps its own fields (name, count, totals) whenever one of its rows is on the
    page; when some of its rows are on other pages it says how many (``rows_on_other_pages``)."""
    lists = _row_lists(node)
    out = {key: value for key, value in node.items() if key not in lists}
    held = kept = 0
    for key in lists:
        rows: list[dict[str, Any]] = []
        for row in node[key]:
            if _row_lists(row):
                sub, sub_held, sub_kept = _cut(row, keep)
                held, kept = held + sub_held, kept + sub_kept
                if sub_kept:
                    rows.append(sub)
            else:
                held += 1
                if id(row) in keep:
                    kept += 1
                    rows.append(row)
        if rows:
            out[key] = rows
    if 0 < kept < held:
        out["rows_on_other_pages"] = held - kept
    return out, held, kept


def page_report(data: dict[str, Any], offset: int, limit: int, budget: int = PAGE_CHARS) -> dict[str, Any]:
    """One page of a report: at most ``limit`` detail rows from ``offset``, stopping early at ``budget`` characters
    (always at least one row), with ``total_rows`` / ``has_more`` / ``next_offset``. A report that fits on one page
    comes back whole."""
    rows = list(_detail_rows(data))
    total = len(rows)
    page: list[dict[str, Any]] = []
    used = 0
    for row in rows[offset:offset + limit]:
        size = len(json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str)) + 1
        if page and used + size > budget:
            break
        page.append(row)
        used += size
    end = offset + len(page)
    paging: dict[str, Any] = {"total_rows": total}
    if offset == 0 and end >= total:
        return {**paging, **data}
    body, _, _ = _cut(data, {id(row) for row in page})
    paging.update(offset=offset, rows_on_page=len(page), has_more=end < total)
    if end < total:
        paging["next_offset"] = end
    return {**paging, **body}


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Run a report"))
    async def run_report(
        report: Annotated[str, Field(description="Report key: profit_and_loss, profit_and_loss_detail, profit_and_loss_comparison, "
                                                 "profit_and_loss_percent_of_income, profit_and_loss_ytd_comparison, balance_sheet, "
                                                 "balance_sheet_summary, balance_sheet_comparison, balance_sheet_detail, cash_flow, "
                                                 "trial_balance, general_ledger, journal, transaction_list_by_date, "
                                                 "transaction_detail_by_account, recent_transactions, account_quickreport, "
                                                 "ar_aging_summary, ar_aging_detail, ap_aging_summary, ap_aging_detail, "
                                                 "customer_balance_summary, customer_balance_detail, vendor_balance_summary, "
                                                 "vendor_balance_detail, open_invoices, unpaid_bills, collections, invoice_list, "
                                                 "invoices_and_received_payments, transaction_list_by_customer, sales_by_customer_summary, "
                                                 "sales_by_customer_detail, sales_by_product_summary, sales_by_product_detail, "
                                                 "income_by_customer_summary, estimates_by_customer, deposit_detail, unbilled_charges, "
                                                 "time_activities_by_customer, unbilled_time, expenses_by_vendor_summary, "
                                                 "transaction_list_by_vendor, purchases_by_vendor_detail, purchases_by_product_detail, "
                                                 "check_detail, bill_payment_list, bills_and_applied_payments, account_list, "
                                                 "customer_contact_list, vendor_contact_list, product_service_list, terms_list, "
                                                 "payment_method_list, reconciliation.")],
        period: Annotated[str | None, Field(description="Report period as the picker names it, resolved against the workspace date: "
                                                        "This month, This month to date, Last month, This quarter, Last quarter, This year, "
                                                        "This year to date, Last year, Last 12 months, Last 30 days, All Dates, ... Default: "
                                                        "the report page's default (This year to date; balance and aging reports: today).")] = None,
        date_from: Annotated[str | None, Field(description="Custom start YYYY-MM-DD (overrides period).")] = None,
        date_to: Annotated[str | None, Field(description="Custom end YYYY-MM-DD.")] = None,
        as_of: Annotated[str | None, Field(description="As-of date YYYY-MM-DD for balance sheet, aging, balance and open item reports.")] = None,
        accounting_method: Annotated[Literal["Accrual", "Cash"], Field(description="Accrual (default) or Cash basis.")] = "Accrual",
        customer_id: Annotated[int | None, Field(description="Customer filter (open_invoices, transaction_list_by_customer, time reports).")] = None,
        account_id: Annotated[int | None, Field(description="Account (account_quickreport; reconciliation: latest of this account).")] = None,
        reconciliation_id: Annotated[int | None, Field(description="Reconciliation (reconciliation report).")] = None,
        limit: Annotated[int, Field(description=f"Most detail rows (transaction lines, list rows) per page, 1-{MAX_ROWS}. "
                                                f"A page also stops at about {PAGE_CHARS:,} characters, so wide rows give "
                                                "fewer; follow `next_offset`.")] = DEFAULT_ROWS,
        offset: Annotated[int, Field(description="Detail rows to skip (the previous page's `next_offset`).")] = 0,
    ) -> dict[str, Any]:
        """Run a standard report as the report page shows it: title, period label, columns and rows (totals and sections
        included; empty cells are left out). Long reports (general ledger, journal, transaction detail, P&L / balance
        sheet detail) are paged by their detail rows: `total_rows` counts them, `has_more` says whether more remain and
        `next_offset` reaches the next page. A group, account or section keeps its name and totals on every page that
        shows one of its rows, and `rows_on_other_pages` says when some of its rows are on other pages. For one
        account's transactions use report=account_quickreport with account_id."""
        key = report.strip().lower().replace(" ", "_").replace("-", "_")
        if key not in REPORTS:
            raise ToolError(f"Unknown report {report!r}. Valid report keys: {', '.join(REPORTS)}.")
        if limit < 1 or limit > MAX_ROWS:
            raise ToolError(f"Argument 'limit' must be between 1 and {MAX_ROWS} (got {limit}).")
        if offset < 0:
            raise ToolError(f"Argument 'offset' must be 0 or greater (got {offset}).")
        path, kind = REPORTS[key]
        today = await store.today()
        params: dict[str, Any] = {}
        if kind == "window":
            label = period or "This year to date"
            start, end = store.iso_date(date_from, "date_from"), store.iso_date(date_to, "date_to")
            if start or end:
                params.update(from_date=start, to_date=end, report_period="Custom dates")
            else:
                if label not in PERIODS:
                    raise ToolError(f"Argument 'period' must be one of: {', '.join(PERIODS)} (got {period!r}).")
                begin, finish = resolve_period(label, today)
                params.update(from_date=begin.isoformat() if begin else None, to_date=finish.isoformat() if finish else None,
                              report_period=label)
        elif kind == "as_of":
            if as_of:
                params["as_of"] = store.iso_date(as_of, "as_of")
            elif period:
                if period not in PERIODS:
                    raise ToolError(f"Argument 'period' must be one of: {', '.join(PERIODS)} (got {period!r}).")
                _, finish = resolve_period(period, today)
                params.update(as_of=(finish or today).isoformat(), report_period=period)
        if key in _METHOD_REPORTS:
            params["accounting_method"] = accounting_method
        if key in _CUSTOMER_REPORTS and customer_id is not None:
            params["customer_id"] = customer_id
        if key == "account_quickreport":
            if account_id is None:
                raise ToolError("The account_quickreport report needs 'account_id'.")
            await store.fetch(f"/accounts/{account_id}")
            path = path.format(account_id=account_id)
        if key == "reconciliation":
            if reconciliation_id is None and account_id is None:
                raise ToolError("The reconciliation report needs 'reconciliation_id' or 'account_id'.")
            params.update(reconciliation_id=reconciliation_id, account_id=account_id)
        data = await store.fetch(f"/reports{path}", **params)
        data = _strip(data if isinstance(data, dict) else {"rows": data})
        total = sum(1 for _ in _detail_rows(data))
        if offset and offset >= total:
            raise ToolError(f"Argument 'offset' ({offset}) is past the end: this report has {total} detail rows.")
        return {"report": key, **page_report(data, offset, limit)}

    @mcp.tool(annotations=read_only("Audit log"))
    async def get_audit_log(
        date_from: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        date_to: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        category: Annotated[str | None, Field(description="Event category filter of the page (e.g. transactions, lists, settings).")] = None,
        search: Annotated[str | None, Field(description="Text to look for in the events.")] = None,
        transaction_id: Annotated[int | None, Field(description="Only the history of this transaction.")] = None,
        name: Annotated[str | None, Field(description="Customer / vendor name filter.")] = None,
        page: Annotated[int, Field(description="Page number (50 events per page).")] = 1,
    ) -> dict[str, Any]:
        """The Audit log (Reports > Audit Log): who changed what and when, newest first, with the event's details."""
        if page < 1:
            raise ToolError("Argument 'page' must be 1 or greater.")
        data = await store.fetch("/reports/audit-log", from_date=store.iso_date(date_from, "date_from"),
                                 to_date=store.iso_date(date_to, "date_to"), category=category, search=search,
                                 transaction_id=transaction_id, name=name, page=page, page_size=50)
        return _strip(data or {})
