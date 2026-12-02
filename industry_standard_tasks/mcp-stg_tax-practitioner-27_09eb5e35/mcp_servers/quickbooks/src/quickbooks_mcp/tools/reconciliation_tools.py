"""Reconcile: the setup screen, an in-progress reconciliation with its items, finishing it, and the history."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import additive, destructive, read_only, require_found, result
from quickbooks_mcp.tools.account_tools import account_or_error


async def recon_or_error(reconciliation_id: int) -> dict[str, Any]:
    return await require_found(f"/reconciliations/{reconciliation_id}", "Reconciliation", "reconciliation_id", reconciliation_id)


async def _require_open(data: dict[str, Any]) -> None:
    """Refuse a change to a reconciliation that is already completed (it is in the account's history)."""
    history = await store.fetch(f"/reconciliations/history/{data.get('account_id')}") or {}
    if any(item.get("id") == data.get("reconciliation_id") for item in history.get("items") or []):
        raise ToolError(f"Reconciliation {data.get('reconciliation_id')} is already completed.")


def _charges(prefix: str, date: str | None, amount: float, account_id: int | None) -> dict[str, Any]:
    return {f"{prefix}_date": store.iso_date(date, f"{prefix}_date"), f"{prefix}_amount": float(amount or 0),
            f"{prefix}_account_id": account_id}


async def _check_charge(prefix: str, date: str | None, amount: float, account_id: int | None) -> None:
    if amount and amount < 0:
        raise ToolError(f"Argument '{prefix}_amount' must not be negative.")
    if amount and amount > 0:
        if not date:
            raise ToolError(f"A {prefix.replace('_', ' ')} needs '{prefix}_date' (YYYY-MM-DD).")
        if account_id is None:
            raise ToolError(f"A {prefix.replace('_', ' ')} needs '{prefix}_account_id' (the account it is booked to).")
        await account_or_error(account_id, f"{prefix}_account_id")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Reconcile status of an account"))
    async def get_reconciliation_status(account_id: Annotated[int, Field(description="Bank or credit card account id.")]) -> dict[str, Any]:
        """The Reconcile screen for an account: its beginning balance (the last reconciled balance), the in-progress
        reconciliation if one was started (id, statement date and balance, cleared balance, difference), and the account's
        completed reconciliations (statement date, ending balance, reconciled on)."""
        await account_or_error(account_id)
        setup = await store.fetch("/reconciliations/setup", account_id=account_id) or {}
        active = await store.fetch(f"/reconciliations/by-account/{account_id}", missing_ok=True)
        history = await store.fetch(f"/reconciliations/history/{account_id}") or {}
        out: dict[str, Any] = {**setup, "completed_reconciliations": history.get("items") or []}
        if isinstance(active, dict):
            out["in_progress"] = {key: value for key, value in active.items() if key != "transactions"}
            out["in_progress"]["transaction_count"] = len(active.get("transactions") or [])
        else:
            out["in_progress"] = None
        return out

    @mcp.tool(annotations=read_only("Get reconciliation"))
    async def get_reconciliation(
        reconciliation_id: Annotated[int, Field(description="Reconciliation id.")],
        only: Annotated[str | None, Field(description="'cleared' or 'uncleared' to list only those items.")] = None,
    ) -> dict[str, Any]:
        """A reconciliation as the reconcile page shows it: statement date and ending balance, beginning balance, cleared
        balance, difference, charges / payments totals, and every item (register row id, date, type, ref no., payee, memo,
        charge or payment amount, cleared flag)."""
        data = await recon_or_error(reconciliation_id)
        items = list(data.get("transactions") or [])
        if only == "cleared":
            items = [row for row in items if row.get("is_cleared")]
        elif only == "uncleared":
            items = [row for row in items if not row.get("is_cleared")]
        elif only is not None:
            raise ToolError("Argument 'only' must be 'cleared' or 'uncleared'.")
        return {**{k: v for k, v in data.items() if k != "transactions"}, "items": items, "item_count": len(items)}

    @mcp.tool(annotations=read_only("Reconciliation reports"))
    async def list_reconciliations() -> dict[str, Any]:
        """Completed reconciliations of every account (the Reconciliation reports list), with the latest per account."""
        summary = await store.fetch("/reconciliations/summary") or {}
        reports = await store.fetch("/reports/reconciliation-reports", missing_ok=True)
        return {"latest_per_account": summary.get("rows") or [], "reports": reports}

    @mcp.tool(annotations=additive("Start reconciling"))
    async def start_reconciliation(
        account_id: Annotated[int, Field(description="Bank or credit card account to reconcile.")],
        statement_date: Annotated[str, Field(description="Statement ending date YYYY-MM-DD.")],
        statement_balance: Annotated[float, Field(description="Statement ending balance.")],
        service_charge_amount: float = 0,
        service_charge_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        service_charge_account_id: int | None = None,
        interest_earned_amount: float = 0,
        interest_earned_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        interest_earned_account_id: int | None = None,
        finance_charge_amount: float = 0,
        finance_charge_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        finance_charge_account_id: int | None = None,
    ) -> dict[str, Any]:
        """Start reconciling an account (Reconcile > Start reconciling). Every unreconciled register row up to the statement
        date becomes an item (only the charges entered here start ticked); service charges, interest and finance charges
        given here are recorded as transactions. If a reconciliation of that account is already in progress, it is
        restarted with these figures."""
        account = await account_or_error(account_id)
        if account.get("account_type") not in ("Bank", "Credit Card"):
            raise ToolError(f"Account {account_id} ({account.get('name')}) is a {account.get('account_type')} account; "
                            "only bank and credit card accounts are reconciled.")
        await _check_charge("service_charge", service_charge_date, service_charge_amount, service_charge_account_id)
        await _check_charge("interest_earned", interest_earned_date, interest_earned_amount, interest_earned_account_id)
        await _check_charge("finance_charge", finance_charge_date, finance_charge_amount, finance_charge_account_id)
        body = {"account_id": account_id, "statement_date": store.iso_date(statement_date, "statement_date"),
                "statement_balance": float(statement_balance),
                **_charges("service_charge", service_charge_date, service_charge_amount, service_charge_account_id),
                **_charges("interest_earned", interest_earned_date, interest_earned_amount, interest_earned_account_id),
                **_charges("finance_charge", finance_charge_date, finance_charge_amount, finance_charge_account_id)}
        started = await client.post("/reconciliations/start", body) or {}
        rid = started.get("reconciliation_id")
        detail = await store.fetch(f"/reconciliations/{rid}") if rid else {}
        return result("started", "Reconciliation", {k: v for k, v in (detail or {}).items() if k != "transactions"},
                      reconciliation_id=rid, item_count=len((detail or {}).get("transactions") or []))

    @mcp.tool(annotations=destructive("Tick or untick reconciliation items"))
    async def set_reconciliation_items_cleared(
        reconciliation_id: Annotated[int, Field(description="Reconciliation id.")],
        register_transaction_ids: Annotated[list[int], Field(description="Items to change, by register row id (the `id` of "
                                                                         "get_reconciliation's items).")],
        cleared: Annotated[bool, Field(description="true ticks them as cleared, false unticks them.")],
    ) -> dict[str, Any]:
        """Tick or untick items of an in-progress reconciliation (the checkmark column); returns the new cleared balance
        and difference."""
        data = await recon_or_error(reconciliation_id)
        await _require_open(data)
        known = {row.get("id") for row in data.get("transactions") or []}
        unknown = [i for i in register_transaction_ids if i not in known]
        if unknown or not register_transaction_ids:
            raise ToolError(f"Not items of reconciliation {reconciliation_id}: {unknown or 'none given'} "
                            "(argument 'register_transaction_ids').")
        updated = await client.patch(f"/reconciliations/{reconciliation_id}/toggle",
                                     {"register_transaction_ids": list(dict.fromkeys(register_transaction_ids)), "is_cleared": cleared}) or {}
        return result("updated", "Reconciliation", {k: v for k, v in updated.items() if k != "transactions"},
                      reconciliation_id=reconciliation_id)

    @mcp.tool(annotations=destructive("Edit reconciliation info"))
    async def edit_reconciliation_info(
        reconciliation_id: Annotated[int, Field(description="Reconciliation id.")],
        statement_balance: Annotated[float | None, Field(description="New statement ending balance.")] = None,
        statement_date: Annotated[str | None, Field(description="New statement date YYYY-MM-DD.")] = None,
        service_charge_amount: float | None = None,
        service_charge_date: str | None = None,
        service_charge_account_id: int | None = None,
        interest_earned_amount: float | None = None,
        interest_earned_date: str | None = None,
        interest_earned_account_id: int | None = None,
        finance_charge_amount: float | None = None,
        finance_charge_date: str | None = None,
        finance_charge_account_id: int | None = None,
    ) -> dict[str, Any]:
        """Edit the statement info of an in-progress reconciliation (Edit info > Save). Fields not passed keep their value;
        like the drawer's Save, every field is sent and the charge transactions follow."""
        data = await recon_or_error(reconciliation_id)
        await _require_open(data)
        pick = lambda given, key: given if given is not None else data.get(key)  # noqa: E731
        merged = {
            "statement_balance": float(pick(statement_balance, "statement_balance") or 0),
            "statement_date": store.iso_date(statement_date, "statement_date") or data.get("statement_date"),
        }
        for prefix, amount, day, acct in (
            ("service_charge", service_charge_amount, service_charge_date, service_charge_account_id),
            ("interest_earned", interest_earned_amount, interest_earned_date, interest_earned_account_id),
            ("finance_charge", finance_charge_amount, finance_charge_date, finance_charge_account_id),
        ):
            m_amount = float(pick(amount, f"{prefix}_amount") or 0)
            m_date = store.iso_date(day, f"{prefix}_date") if day is not None else data.get(f"{prefix}_date")
            m_acct = pick(acct, f"{prefix}_account_id")
            await _check_charge(prefix, m_date, m_amount, m_acct)
            merged.update({f"{prefix}_date": m_date, f"{prefix}_amount": m_amount, f"{prefix}_account_id": m_acct})
        updated = await client.patch(f"/reconciliations/{reconciliation_id}/edit-info", merged) or {}
        return result("updated", "Reconciliation", {k: v for k, v in updated.items() if k != "transactions"},
                      reconciliation_id=reconciliation_id)

    @mcp.tool(annotations=destructive("Finish reconciliation"))
    async def finish_reconciliation(reconciliation_id: Annotated[int, Field(description="Reconciliation id.")]) -> dict[str, Any]:
        """Finish a reconciliation (Finish now): every cleared item's register row is marked reconciled and the
        reconciliation is completed. The app does not require the difference to be 0; the result reports it."""
        data = await recon_or_error(reconciliation_id)
        await _require_open(data)
        done = await client.post(f"/reconciliations/{reconciliation_id}/finish") or {}
        return result("completed", "Reconciliation", done, reconciliation_id=reconciliation_id,
                      difference_at_finish=data.get("difference"))
