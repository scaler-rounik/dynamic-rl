"""Read-only views: dashboard, Sales Tax Report, economic nexus insights, detailed analysis."""

from __future__ import annotations

import math
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.tools._common import (
    fail,
    iso,
    parse_date,
    read_only,
    resolve_state_code,
    state_name,
    today,
)
from taxjar_mcp.tools._report_view import TAB_TITLES, render_tab

_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _month_index(month: str) -> int:
    """Months since year 0 for a "YYYY-MM" string (0 when it is not one)."""
    if not _PERIOD_RE.match(month or ""):
        return 0
    return int(month[:4]) * 12 + int(month[5:7]) - 1


def _thousands(value: float) -> str:
    """614900 -> "$615k", 99200 -> "$99.2k", 4434345 -> "$4.4M" (frontend formatThousands)."""
    if value >= 1_000_000:
        millions = value / 1_000_000
        return f"${_js_round(millions)}M" if millions >= 10 else f"${_js_fixed1(millions)}M"
    thousands = value / 1000
    if thousands >= 100 or thousands == int(thousands):
        return f"${_js_round(thousands)}k"
    return f"${_js_fixed1(thousands)}k"


def _js_round(value: float) -> int:
    """JavaScript Math.round for the non-negative amounts printed here (half rounds up)."""
    return math.floor(value + 0.5)


def _js_fixed1(value: float) -> str:
    """JavaScript toFixed(1) for the non-negative amounts printed here (it rounds the
    number's exact binary value, which Decimal(float) reproduces)."""
    return f"{Decimal(value).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}"


def _floor_percent(value: float, threshold: Optional[float]) -> int:
    if not threshold or threshold <= 0:
        return 0
    return math.floor(value / threshold * 100)


def _nexus_card(row: dict[str, Any]) -> dict[str, Any]:
    """What a state's Economic Nexus Insights card prints (NexusInsightCard)."""
    sales = float(row.get("sales_amount") or 0)
    threshold = float(row.get("threshold_amount") or 0)
    count_threshold = row.get("threshold_count")
    has_count_threshold = count_threshold is not None
    return {
        "sales": f"{_thousands(sales)} of {_thousands(threshold)}",
        "sales_percent": _floor_percent(sales, threshold),
        "transactions": str(row.get("transaction_count")) if has_count_threshold else "N/A",
        "transactions_percent": (
            _floor_percent(float(row.get("transaction_count") or 0), float(count_threshold or 1))
            if has_count_threshold
            else 0
        ),
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get Dashboard"))
    def get_dashboard() -> dict[str, Any]:
        """Read the Dashboard: one tile per state. `collecting_states` are the states
        "in which you are collecting sales tax and filing manually" (the tile's big figure
        is `actual_collected`; `warning` true = "Collection seems off"); `expected_states`
        are states "where you may have nexus, but are not collecting" (the big figure is
        `expected_due`). Every tile also has next_filing_due, filing_frequency, gross_sales,
        actual_collected and expected_due (the three figures of its hover popover).

        Also returns `autofile_states` — only the states whose AutoFile enrollment is
        PENDING, with the notice that goes with them (a state whose AutoFile is active is
        not listed there) — the year's `summary` totals (gross_sales, taxed_sales,
        sales_tax_collected) and `todos`, the right rail's "To-dos (N)" panel: `count` and
        `items`, each with kind, state_code, state_name, the `title` the panel prints and
        links ("Register in <State>" for a state where economic nexus is met but no State
        Tax ID is on file; "File <period> return for <State>" for a registered state with a
        filing period due on or before the app's date that no closing filing has completed,
        the period being the one the app names), `href` (the
        page the link opens: the state's settings, Economic Nexus Insights, or Record a
        filing for the state) and `due_by` ("Due <date>" beside a filing to-do). An empty
        list is the panel's "Congrats, you've completed all your to-do's!".

        A tile prints nothing of the state's settings beyond its filing frequency. From a
        tile: the wrench icon beside the filing frequency opens that state's settings
        (get_state_settings); the figure and the "Sales Tax Report" button open its report
        (get_sales_tax_report — on the Actual tab for a collecting state, on the Expected
        tab for an expected one).
        """
        return client.get("/api/dashboard")

    @mcp.tool(annotations=read_only("Get Sales Tax Report"))
    def get_sales_tax_report(
        state: str,
        period: Optional[str] = None,
        tab: Literal["actual", "expected", "insights", "all"] = "actual",
    ) -> dict[str, Any]:
        """Read a state's Sales Tax Report (the /summary/<STATE> page a Dashboard tile's
        amount and "Sales Tax Report" button open) exactly as the page prints it, for one
        filing period and one tab.

        - state: two-letter code or name of a state on the account.
        - period: a month "YYYY-MM" inside the filing period wanted. Omit it for the page as
          it first opens (the period containing the app's current month). To step like the
          page's previous / next arrows, pass the `period.prev_period` or `period.next_period`
          of a result; there is no limit in either direction, and a period with no stored
          figures prints zeros.
        - tab: the page has three tabs and opens on the first. `actual` (default) is "Actual
          Sales Tax Collected" — what was collected; `expected` is "Expected Sales Tax Due" —
          what TaxJar calculates is owed, which can differ from what was collected;
          `insights` is "Transaction insights". `all` returns the three together.

        The result has the page header (state, `filing_frequency`, `tax_source`,
        `shipping_taxable`, `gross_sales`), `period` (month_label such as "July 2026" or
        "CA Q3 2026", range_label, prev_period / next_period, and `figures_month` — the month
        whose stored figures are printed), `tabs` (the page's tabs) and the tab asked for.

        `actual` and `expected` each hold, top to bottom:
        - `lines`: the summary block — label, `amount` (sales) and `tax` (the `tax_column`,
          e.g. "Tax Collected" or "Expected Tax Due"); the Deductions/Exemptions line
          carries its `breakdown`.
        - `tables`: the jurisdiction breakdown and any state schedule (county / city /
          district rows, Washington B&O lines, California Schedules A and B, New York
          Schedule H ...). `columns` are the printed headers; each row has its `code`, its
          name and one value per header. A "Tax Rate" is a fraction (0.0335 prints as 3.35%).
          `under_line` names the summary line the table expands; `totals` are its own
          closing lines.
        - `totals`: the closing block — total tax, credits and discounts (negative when the
          page prints them in parentheses), "Sales tax payments made" (the filings recorded
          for the period) and the amount due with its `due_date`.

        `insights` has the period's transaction and variance counts; list_transactions with
        state, start, end and variance=over|under lists the transactions behind them.

        A state that files less often than monthly labels the whole filing period but prints
        the figures stored for a single month of it; `figures_month` and `notes` say which.
        The page can only show such a period two ways — as first opened, or as its arrows
        reach it — and this tool returns one of those, never another month's figures.

        `record_filing` is the page's "Record a filing" button: record_filing(state,
        period_month=..., amount=...) does the same. The button pre-fills Amount paid from
        the Expected tab; that `amount` is given when the expected tab is asked for.
        """
        code = resolve_state_code(state)
        wanted: Optional[str] = None
        if period is not None and period.strip():
            wanted = period.strip()
            if not _PERIOD_RE.match(wanted):
                fail(f"period: '{period}' must be a month written YYYY-MM, e.g. 2026-07.")

        def fetch(month: Optional[str]) -> dict[str, Any]:
            return client.get(
                f"/api/summary/{code}",
                params={"period": month} if month else None,
                not_found=(
                    f"{state_name(code)} ({code}) is not one of this account's nexus states, "
                    "and only those have a Sales Tax Report. Use list_nexus_states to see "
                    "them; get_detailed_analysis_report lists the sales in states without "
                    "nexus."
                ),
            )

        current = today()
        current_month = f"{current.year:04d}-{current.month:02d}"
        data = fetch(wanted)
        shown = dict(data.get("period") or {})
        start = str(shown.get("period") or "")
        figures_month = wanted or current_month
        notes: list[str] = []
        if wanted and wanted not in (start, current_month):
            # A month inside a longer filing period. The page only reaches that period with
            # its arrows, which load it by its first month.
            data = fetch(start)
            shown = dict(data.get("period") or {})
            figures_month = start
            notes.append(
                f"{wanted} lies inside the filing period '{shown.get('month_label')}'. The page "
                f"reaches that period with its arrows, which show it by its first month "
                f"({start}); this is that view."
            )
        length = _month_index(start) - _month_index(str(shown.get("prev_period") or start))
        if length > 1:
            label = shown.get("month_label")
            notes.append(
                f"'{label}' ({shown.get('range_label')}) is a {length}-month filing period, but "
                f"the page prints the figures stored for one month of it: {figures_month}."
            )
            holds_today = 0 <= _month_index(current_month) - _month_index(start) < length
            if figures_month != start:
                notes.append(
                    f"{figures_month} is the app's current month: this is how the page first "
                    f"opens. Reached with the arrows, the same period prints the figures of "
                    f"its first month instead (period='{start}')."
                )
            elif holds_today and current_month != start:
                notes.append(
                    f"This is the period as the arrows reach it. When first opened, the page "
                    f"prints the figures of the app's current month instead "
                    f"(omit period, or period='{current_month}')."
                )
        shown["figures_month"] = figures_month

        actual = data.get("actual") or {}
        expected = data.get("expected") or {}
        result: dict[str, Any] = {
            "state_code": data.get("state_code"),
            "state_name": data.get("state_name"),
            "filing_frequency": data.get("filing_frequency"),
            "tax_source": data.get("tax_source"),
            "shipping_taxable": data.get("shipping_taxable"),
            "period": shown,
            "gross_sales": data.get("gross_sales"),
            "tabs": dict(TAB_TITLES),
        }
        if tab in ("all", "actual"):
            result["actual"] = {"tab": TAB_TITLES["actual"], **render_tab(actual, expected=False)}
        if tab in ("all", "expected"):
            result["expected"] = {
                "tab": TAB_TITLES["expected"],
                **render_tab(expected, expected=True),
            }
        if tab in ("all", "insights"):
            result["insights"] = {"tab": TAB_TITLES["insights"], **(data.get("insights") or {})}
        # The button reads "overdue" once the period's due date has passed. It pre-fills
        # Amount paid with the Expected tab's state + local sales tax, cut to one decimal.
        due_date = actual.get("due_date")
        overdue = bool(due_date) and str(due_date) < iso(current)
        button: dict[str, Any] = {
            "button": "Record an overdue filing" if overdue else "Record a filing",
            "state": data.get("state_code"),
            "period_month": start,
        }
        if tab in ("all", "expected"):
            button["amount"] = math.trunc(
                (float(expected.get("state_tax") or 0) + float(expected.get("local_tax") or 0))
                * 10
            ) / 10
        result["record_filing"] = button
        if notes:
            result["notes"] = notes
        return result

    @mcp.tool(annotations=read_only("Get Economic Nexus Insights"))
    def get_economic_nexus_insights() -> dict[str, Any]:
        """Read Economic Nexus Insights: the page's two groups of state cards, "States
        where you may have economic nexus" (`states_met`) and "States approaching economic
        nexus" (`states_approaching`), plus `last_updated_at`, when the evaluation ran.

        The page has a card only for a state that has met or is approaching a threshold.
        A state that is on neither list has no card: the app shows nothing about its
        evaluation, here or on any other screen, and `notes` repeats that.

        Each state carries the stored evaluation — sales_amount, threshold_amount,
        transaction_count, threshold_count (null when the state has no transaction-count
        threshold) and the look-back labels — and `card`, the two lines its card prints:
        `sales` (rounded, e.g. "$113k of $100k") with `sales_percent`, and `transactions`
        with `transactions_percent`. The card prints the transaction count only for a state
        that has a count threshold, "N/A" otherwise, and never prints the count threshold
        itself.
        """
        data = client.get("/api/economic_nexus")
        for group in ("states_met", "states_approaching"):
            data[group] = [{**row, "card": _nexus_card(row)} for row in data.get(group) or []]
        data["notes"] = [
            "Only states that have met or are approaching a threshold are listed, as on the "
            "page. A state that is not listed has no card, and its evaluation figures are "
            "not shown anywhere in the app."
        ]
        return data

    @mcp.tool(annotations=read_only("Get Detailed Analysis Report"))
    def get_detailed_analysis_report(
        start: Optional[str] = None, end: Optional[str] = None
    ) -> dict[str, Any]:
        """Read the Detailed Analysis report (Reports → Detailed analysis): per-state sales,
        actual tax collected, expected tax due, the difference and which amount to remit, for
        states with nexus and — separately — states without nexus.

        - start / end: date range (YYYY-MM-DD or MM/DD/YYYY). Default: January 1 of the
          current year through the end of the current month.
        """
        params = {
            "start": iso(parse_date(start, "start")) if start else None,
            "end": iso(parse_date(end, "end")) if end else None,
        }
        return client.get("/api/reports/detailed_analysis", params=params)
