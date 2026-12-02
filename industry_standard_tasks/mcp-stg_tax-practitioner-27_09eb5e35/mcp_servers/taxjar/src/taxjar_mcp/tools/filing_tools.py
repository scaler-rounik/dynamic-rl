"""Filing History (the /payments pages): list, record, edit and delete recorded filings."""

from __future__ import annotations

import math
import re
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.client import BackendError
from taxjar_mcp.tools._common import (
    fail,
    parse_date,
    read_only,
    resolve_state_code,
    state_name,
    today,
    write,
)
from taxjar_mcp.tools._constants import DISTRICT_BY_CODE, FILING_DESCRIPTION_MAX

PAYMENTS_PATH = "/api/payments"

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
_MONTH_ARG_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_MONTH_RE = re.compile(r"^([A-Za-z]+)\s+(\d{4})$")  # "May 2026"
_QUARTER_RE = re.compile(r"^Q([1-4])\s+(\d{4})$")  # "Q2 2026"
_NY_QUARTER_RE = re.compile(r"^NY\s+Q([1-3])\s+(\d{4})$")  # "NY Q2 2026"
_NY_Q4_RE = re.compile(r"^NY\s+Q4\s+(\d{4})-(\d{4})$")  # "NY Q4 2025-2026"
_HALF_RE = re.compile(r"^(First|Second)\s+Half\s+(\d{4})$")  # "First Half 2026"
_YEAR_RE = re.compile(r"^Year\s+(\d{4})$")  # "Year 2026"
_FISCAL_RE = re.compile(r"^Fiscal Year\s+(\d{4})-(\d{4})$")  # "Fiscal Year 2025-2026"


def _months(year: int, start_month: int, count: int) -> set[str]:
    index = year * 12 + (start_month - 1)
    return {f"{(index + i) // 12:04d}-{(index + i) % 12 + 1:02d}" for i in range(count)}


def covered_months(period_name: str) -> set[str]:
    """"YYYY-MM" months a pay-period name spans (mirrors frontend/lib/filingPeriods.ts)."""
    name = period_name.strip()
    match = _MONTH_RE.match(name)
    if match and match.group(1).lower() in _MONTHS:
        return {f"{int(match.group(2)):04d}-{_MONTHS[match.group(1).lower()]:02d}"}
    match = _QUARTER_RE.match(name)
    if match:
        return _months(int(match.group(2)), (int(match.group(1)) - 1) * 3 + 1, 3)
    match = _NY_QUARTER_RE.match(name)
    if match:  # NY quarters start in March: Q1=Mar, Q2=Jun, Q3=Sep.
        return _months(int(match.group(2)), 3 + (int(match.group(1)) - 1) * 3, 3)
    match = _NY_Q4_RE.match(name)
    if match:  # NY Q4 = Dec (start year) .. Feb (end year).
        return _months(int(match.group(1)), 12, 3)
    match = _HALF_RE.match(name)
    if match:
        return _months(int(match.group(2)), 1 if match.group(1) == "First" else 7, 6)
    match = _YEAR_RE.match(name)
    if match:
        return _months(int(match.group(1)), 1, 12)
    match = _FISCAL_RE.match(name)
    if match:  # Fiscal year runs Jul (start year) .. Jun (end year).
        return _months(int(match.group(1)), 7, 12)
    return set()


def _mdy(value: Any) -> str:
    """Date -> the "MM/DD/YYYY" string the Date of filing field submits."""
    return f"{value.month:02d}/{value.day:02d}/{value.year:04d}"


def _money(value: float, arg: str) -> float:
    if not math.isfinite(value):
        fail(f"{arg}: is not a number.")
    if value < 0:
        fail(f"{arg}: must be greater than or equal to 0.")
    return value


def _description(value: str) -> Optional[str]:
    if len(value) > FILING_DESCRIPTION_MAX:
        fail(
            f"description: {len(value)} characters is over the Description/notes limit of "
            f"{FILING_DESCRIPTION_MAX}."
        )
    return value or None


def _filing_state(state: str) -> dict[str, Any]:
    """Resolve a state to the Record-a-filing State dropdown option (nexus states only)."""
    code = resolve_state_code(state)
    options = client.get(f"{PAYMENTS_PATH}/states")
    for option in options:
        if option.get("code") == code:
            return option
    offered = ", ".join(option.get("code", "") for option in options) or "(none)"
    fail(
        f"state: {state_name(code)} ({code}) is not in the Record a filing State dropdown, "
        f"which lists only states that currently have nexus: {offered}."
    )


def _fetch_filing(filing_id: int) -> dict[str, Any]:
    return client.get(
        f"{PAYMENTS_PATH}/{filing_id}",
        not_found=f"filing_id: no filing with id {filing_id}. Use list_filings to find it.",
    )


def _refuse_locked(filing: dict[str, Any], action: str) -> None:
    """Filing History offers no Edit / Delete on a locked row; the backend answers 409."""
    if not filing.get("period_closed"):
        return
    why = (
        "it was filed by AutoFile"
        if filing.get("source") == "autofile"
        else "it was recorded with its period marked closed & paid in full"
    )
    fail(
        f"Filing {filing.get('id')} ({filing.get('state')}, {filing.get('tax_period')}) is "
        f"locked: {why}, so Filing History shows 'Locked' instead of Edit and Delete and the "
        f"app refuses to {action} it. Nothing was changed. A locked filing stays as it is; "
        "a further payment for the period can be recorded with record_filing."
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Filings"))
    def list_filings(
        state: Optional[str] = None, pay_period_id: Optional[int] = None
    ) -> dict[str, Any]:
        """List recorded sales tax filings (Filing History), newest filing date first, with
        the page's header totals `sales_tax_paid` and `discounts`.

        Each filing has id, state, state_name, district_id, pay_period_id, tax_period (the
        period's display name), due_by, tax_amount_paid, discount, filed_on, description,
        close_period, period_closed, return_copy_url and source (`manual` or `autofile`).
        `period_closed` true is the row's green lock: the filing was recorded with its period
        closed (or by AutoFile) and is locked — the row offers no Edit or Delete, and
        update_filing / delete_filing refuse it. Only filings recorded with the period left
        open can be edited or deleted.

        - state: optional two-letter code or name to show one state's filings.
        - pay_period_id: optional pay period id (from list_pay_periods) to show one period.
        """
        params: dict[str, Any] = {"pay_period_id": pay_period_id}
        if state is not None and state.strip():
            params["district_id"] = DISTRICT_BY_CODE[resolve_state_code(state)]
        return client.get(PAYMENTS_PATH, params=params)

    @mcp.tool(annotations=read_only("Get Filing"))
    def get_filing(filing_id: int) -> dict[str, Any]:
        """Read one recorded filing by id (the values its Filing History row and, unless it is
        locked, the Edit a filing form show). `period_closed` true means the filing is locked
        and cannot be edited or deleted."""
        return _fetch_filing(filing_id)

    @mcp.tool(annotations=read_only("List Filing States"))
    def list_filing_states() -> dict[str, Any]:
        """List the states offered by the Record a filing form's State dropdown — the states
        that currently have nexus — with their code, name and district_id."""
        states = client.get(f"{PAYMENTS_PATH}/states")
        return {"states": states, "total": len(states)}

    @mcp.tool(annotations=read_only("List Pay Periods"))
    def list_pay_periods(state: str) -> dict[str, Any]:
        """List a state's filing periods as the Record a filing form's "Filing period"
        dropdown shows them, most recent first: id (the `pay_period_id`), name (e.g.
        "July 2026", "Q2 2026", "Fiscal Year 2025-2026"), due_by (null for fiscal/annual
        periods) and completed (true once a filing closed the period).

        The list holds the periods stored for the state, which need not include the one in
        progress; record_filing with period_month creates a missing current or future period
        where the app can.

        - state: two-letter code or full name.
        """
        code = resolve_state_code(state)
        periods = client.get(
            f"{PAYMENTS_PATH}/pay_periods", params={"district_id": DISTRICT_BY_CODE[code]}
        )
        return {"state": code, "pay_periods": periods, "total": len(periods)}

    @mcp.tool(annotations=write("Record Filing", destructive=True))
    def record_filing(
        state: str,
        amount: float,
        pay_period_id: Optional[int] = None,
        period_name: Optional[str] = None,
        period_month: Optional[str] = None,
        filed_on: Optional[str] = None,
        discount: float = 0,
        description: Optional[str] = None,
        close_period: bool = True,
    ) -> dict[str, Any]:
        """Record a completed sales tax filing in Filing History (Filing History → "Record a
        filing" → "Record filing"). This only records the filing in TaxJar; nothing is
        submitted to the state. Creates a `manual` filing and recomputes the pay period's
        completed flag.

        - state: a state that currently has nexus (list_filing_states).
        - Filing period — give exactly one of:
            * pay_period_id: id from list_pay_periods (must belong to the state);
            * period_name: the period's display name, e.g. "July 2026" or "Q2 2026";
            * period_month: "YYYY-MM" — the period covering that month, as when the form is
              opened from that month's Sales Tax Report. If the state has no period row yet
              for that month, the app creates the missing period rows first — but only from
              the period in progress by its server's own system clock onward (up to 24
              months ahead). That clock can be later than the workspace's date, so the
              period holding the workspace's date may not be creatable; the tool then says
              so and records nothing, as the form reports the period unavailable.
          A period already marked completed can be recorded again (amounts accumulate; the
          result says so in `notes`). On screen that is only possible from the period's
          Sales Tax Report — the form's own dropdown greys out "(Completed)" periods — so
          do it only when a second filing for that period is really what is wanted.
        - amount: Amount paid, a number >= 0 (required).
        - discount: State discount, a number >= 0 (default 0).
        - filed_on: Date of filing, YYYY-MM-DD or MM/DD/YYYY (default: today).
        - description: Description/notes, at most 255 characters.
        - close_period: true (default) = "Yes, mark my period as closed & paid in full";
          false = "Leave period open". A filing recorded with its period closed is locked
          at once: it can no longer be edited or deleted, on screen or with update_filing /
          delete_filing. Leave the period open if the record may still need correcting.
        """
        chosen = [
            name
            for name, value in (
                ("pay_period_id", pay_period_id),
                ("period_name", period_name),
                ("period_month", period_month),
            )
            if value not in (None, "")
        ]
        if len(chosen) != 1:
            fail(
                "Give exactly one of pay_period_id, period_name or period_month to choose the "
                "filing period"
                + (f" (got {', '.join(chosen)})." if chosen else ". Use list_pay_periods to see them.")
            )
        option = _filing_state(state)
        district_id = option["district_id"]
        params: dict[str, Any] = {"district_id": district_id}
        if period_month is not None and period_month != "":
            if not _MONTH_ARG_RE.match(period_month.strip()):
                fail(f"period_month: '{period_month}' must be a month written YYYY-MM, e.g. 2026-07.")
            params["through"] = period_month.strip()
        amount_value = _money(amount, "amount")
        discount_value = _money(discount, "discount")
        filed = parse_date(filed_on, "filed_on") if filed_on else today()
        notes = _description(description or "")

        try:
            periods = client.get(f"{PAYMENTS_PATH}/pay_periods", params=params)
        except BackendError as exc:
            if exc.status == 422 and "through" in params and "horizon" in exc.detail:
                fail(
                    f"period_month: {params['through']} is more than 24 months after the "
                    "current month; the app only creates filing periods up to 24 months "
                    "ahead. Nothing was recorded. Choose an earlier month, or pick a period "
                    "from list_pay_periods."
                )
            raise
        period: Optional[dict[str, Any]] = None
        if pay_period_id is not None:
            period = next((p for p in periods if p.get("id") == pay_period_id), None)
        elif period_name:
            wanted = period_name.strip().lower()
            period = next((p for p in periods if str(p.get("name", "")).lower() == wanted), None)
            if period is None:
                sample = ", ".join(str(p.get("name")) for p in periods[:8]) or "(none)"
                fail(
                    f"period_name: {option['name']} has no filing period named '{period_name}'. "
                    f"Most recent periods: {sample}. Use list_pay_periods for all of them."
                )
        else:
            month = params["through"]
            period = next((p for p in periods if month in covered_months(str(p.get("name", "")))), None)
            if period is None:
                fail(
                    f"period_month: no filing period of {option['name']} covers {month}; the "
                    "form opened from that month's Sales Tax Report reports the period as "
                    "unavailable, and nothing was recorded. The app creates a missing period "
                    "only from the one in progress by its server's own system clock onward, "
                    "and that clock can be later than the workspace's current date "
                    "(get_app_status), so a period that holds the workspace's date can be "
                    "impossible to record, on screen as here. Use list_pay_periods to see the "
                    "periods that exist."
                )
        payload = {
            "district_id": district_id,
            # An id the dropdown does not list is still sent so the server explains it.
            "pay_period_id": period["id"] if period else pay_period_id,
            "filed_on": _mdy(filed),
            "amount": amount_value,
            "discount": discount_value,
            "description": notes,
            "close_period": close_period,
        }
        created = client.post(PAYMENTS_PATH, payload)
        result: dict[str, Any] = {"filing": created}
        if period and period.get("completed"):
            result["notes"] = [
                f"'{period.get('name')}' was already marked completed; this filing was added "
                "to it (amounts accumulate)."
            ]
        return result

    @mcp.tool(annotations=write("Update Filing", destructive=True))
    def update_filing(
        filing_id: int,
        amount: Optional[float] = None,
        discount: Optional[float] = None,
        filed_on: Optional[str] = None,
        description: Optional[str] = None,
        close_period: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Edit a recorded filing (Filing History → "Edit" on a row → "Save changes"). The
        State and Filing period are fixed on the edit form and cannot be changed — delete
        the filing and record a new one to move it. The pay period's completed flag is
        recomputed after the save.

        Only a filing whose period was left open can be edited. A locked filing
        (`period_closed` true in list_filings: recorded with its period closed, or filed by
        AutoFile) has no Edit link; this tool refuses it and nothing changes. Saving with
        close_period=true closes the period and locks this filing from then on.

        Pass only what should change; the other fields keep their current values.

        - filing_id: id from list_filings.
        - amount: Amount paid, a number >= 0.
        - discount: State discount, a number >= 0.
        - filed_on: Date of filing, YYYY-MM-DD or MM/DD/YYYY.
        - description: Description/notes, at most 255 characters ('' clears it).
        - close_period: true = period closed & paid in full, false = leave the period open.
        """
        if all(value is None for value in (amount, discount, filed_on, description, close_period)):
            fail(
                "Nothing to update: pass at least one of amount, discount, filed_on, "
                "description, close_period."
            )
        # The form's own checks come first; then the filing is read, and a locked one is
        # refused before anything is sent.
        new_amount = _money(amount, "amount") if amount is not None else None
        new_discount = _money(discount, "discount") if discount is not None else None
        new_description = _description(description) if description is not None else None
        new_filed = parse_date(filed_on, "filed_on") if filed_on else None
        current = _fetch_filing(filing_id)
        _refuse_locked(current, "edit")
        filed = new_filed or parse_date(str(current.get("filed_on", ""))[:10], "filed_on")
        payload = {
            "district_id": current.get("district_id"),
            "pay_period_id": current.get("pay_period_id"),
            "filed_on": _mdy(filed),
            "amount": new_amount if amount is not None else current.get("tax_amount_paid"),
            "discount": new_discount if discount is not None else current.get("discount"),
            "description": (
                new_description
                if description is not None
                else (current.get("description") or None)
            ),
            "close_period": current.get("close_period") if close_period is None else close_period,
        }
        updated = client.patch(
            f"{PAYMENTS_PATH}/{filing_id}",
            payload,
            not_found=f"filing_id: no filing with id {filing_id}.",
        )
        return {"filing": updated}

    @mcp.tool(annotations=write("Delete Filing", destructive=True))
    def delete_filing(filing_id: int) -> dict[str, Any]:
        """Delete a recorded filing from Filing History (the row's "Delete" link, then "Delete
        filing" in the confirmation). This cannot be undone. The linked pay period's
        completed flag is recomputed afterwards.

        Only a filing whose period was left open can be deleted. A locked filing
        (`period_closed` true in list_filings: recorded with its period closed, or filed by
        AutoFile) has no Delete link; this tool refuses it and nothing changes.

        - filing_id: id from list_filings.
        """
        current = _fetch_filing(filing_id)
        _refuse_locked(current, "delete")
        client.delete(
            f"{PAYMENTS_PATH}/{filing_id}",
            not_found=f"filing_id: no filing with id {filing_id}.",
        )
        return {"deleted": current}
