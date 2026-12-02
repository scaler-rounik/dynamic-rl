"""Chart of accounts, account registers and register rows."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, read_only, require_found, result

BALANCE_SHEET_TYPES = frozenset({"Bank", "Accounts receivable (A/R)", "Other Current Assets", "Fixed Assets", "Other Assets",
                                 "Accounts payable (A/P)", "Credit Card", "Other Current Liabilities",
                                 "Long Term Liabilities", "Equity"})
_LIST_FIELDS = ("id", "name", "account_number", "account_type", "detail_type", "description", "balance", "bank_balance",
                "balance_type", "is_sub_account", "parent_id", "is_active", "is_bank_connected", "display_name")


@lru_cache(maxsize=1)
def detail_types() -> dict[str, list[str]]:
    path = Path(__file__).resolve().parent.parent / "data" / "account_detail_types.json"
    return json.loads(path.read_text(encoding="utf-8"))["detail_types"]


def _account_type(value: str) -> str:
    for option in detail_types():
        if option.lower() == value.strip().lower():
            return option
    raise ToolError(f"Argument 'account_type' must be one of: {', '.join(detail_types())} (got {value!r}).")


def _detail_type(account_type: str, value: str | None) -> str | None:
    if value is None:
        return None
    for option in detail_types()[account_type]:
        if option.lower() == value.strip().lower():
            return option
    raise ToolError(f"Argument 'detail_type' must be one of the detail types of {account_type}: "
                    f"{', '.join(detail_types()[account_type])} (got {value!r}).")


async def account_or_error(account_id: int, arg: str = "account_id") -> dict[str, Any]:
    return await require_found(f"/accounts/{account_id}", "Account", arg, account_id)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List accounts"))
    async def list_accounts(
        account_type: Annotated[str | None, Field(description="Only this type, e.g. Bank, Credit Card, Expenses, Income, "
                                                              "Accounts receivable (A/R), Other Current Liabilities.")] = None,
        search: Annotated[str | None, Field(description="Part of the name, number or description.")] = None,
        status: Annotated[Literal["active", "inactive", "all"], Field(description="Active (default), inactive or all accounts.")] = "active",
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 200,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Chart of accounts: name, number, type, detail type, QuickBooks balance, bank balance, parent account and
        whether it is active / connected to a bank feed, sorted by name."""
        rows = await store.fetch_rows("/accounts", "accounts", account_type=account_type,
                                      is_active={"active": "true", "inactive": "false"}.get(status))
        return store.paginate(rows, search=search, search_columns=("name", "account_number", "description", "display_name"),
                              select=_LIST_FIELDS, limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get account"))
    async def get_account(account_id: Annotated[int, Field(description="Account id.")]) -> dict[str, Any]:
        """One account of the chart of accounts with every field of its edit form."""
        return await account_or_error(account_id)

    @mcp.tool(annotations=read_only("Account register"))
    async def get_account_register(
        account_id: Annotated[int, Field(description="Account id (a bank, card, asset, liability or equity account).")],
        date_from: Annotated[str | None, Field(description="YYYY-MM-DD, inclusive.")] = None,
        date_to: Annotated[str | None, Field(description="YYYY-MM-DD, inclusive.")] = None,
        search: Annotated[str | None, Field(description="Part of the payee, memo, ref no. or account.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """An account's register (Chart of accounts > View register): every register row newest first with date, ref no.,
        type, payee, other account, memo, payment, deposit, reconciled flag and running balance, plus the account's ending
        and bank balance. Row ids are what update_register_transaction / delete_register_transaction take."""
        await account_or_error(account_id)
        data = await store.fetch(f"/accounts/{account_id}/register") or {}
        start, end = store.iso_date(date_from, "date_from"), store.iso_date(date_to, "date_to")

        def keep(row: dict[str, Any]) -> bool:
            day = str(row.get("date") or "")[:10]
            return not ((start and day < start) or (end and day > end))

        page = store.paginate(list(data.get("entries") or []), search=search,
                              search_columns=("payee", "memo", "ref_no", "account", "txn_type"), where=keep,
                              limit=limit, offset=offset)
        return {"account_id": account_id, "account_name": data.get("account_name"), "account_type": data.get("account_type"),
                "ending_balance": data.get("ending_balance"), "bank_balance": data.get("bank_balance"), **page}

    @mcp.tool(annotations=additive("Create account"))
    async def create_account(
        name: Annotated[str, Field(description="Account name.")],
        account_type: Annotated[str, Field(description="Bank, Accounts receivable (A/R), Other Current Assets, Fixed Assets, Other "
                                                       "Assets, Credit Card, Accounts payable (A/P), Other Current Liabilities, Long Term "
                                                       "Liabilities, Equity, Income, Other Income, Cost of Goods Sold, Expenses, Other Expense.")],
        detail_type: Annotated[str | None, Field(description="A detail type of that account type (e.g. Bank: Checking, Savings, "
                                                             "Money Market, Cash on hand, Trust account, Rents Held in Trust).")] = None,
        description: str | None = None,
        parent_id: Annotated[int | None, Field(description="Parent account id: makes this a sub-account.")] = None,
        balance: Annotated[float, Field(description="Opening balance.")] = 0,
        account_number: Annotated[str | None, Field(description="Account number.")] = None,
    ) -> dict[str, Any]:
        """Add an account to the chart of accounts (New account > Save). The balance type follows the account type
        (Balance Sheet or Profit and Loss), as the form sets it."""
        text = name.strip()
        if not text:
            raise ToolError("Argument 'name' is required and cannot be blank.")
        kind = _account_type(account_type)
        if parent_id is not None:
            await account_or_error(parent_id, "parent_id")
        body = compact({"name": text, "account_type": kind, "detail_type": _detail_type(kind, detail_type),
                        "description": (description or "").strip() or None, "is_sub_account": parent_id is not None,
                        "parent_id": parent_id, "balance_type": "Balance Sheet" if kind in BALANCE_SHEET_TYPES else "Profit and Loss",
                        "balance": float(balance or 0), "display_name": text, "account_number": account_number or None})
        body.setdefault("is_sub_account", False)
        created = await client.post("/accounts", body) or {}
        return result("created", "Account", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update account"))
    async def update_account(
        account_id: Annotated[int, Field(description="Account id.")],
        name: str | None = None,
        account_type: str | None = None,
        detail_type: str | None = None,
        description: str | None = None,
        parent_id: Annotated[int | None, Field(description="New parent account; 0 makes it a top-level account.")] = None,
        account_number: str | None = None,
        is_active: Annotated[bool | None, Field(description="false makes the account inactive.")] = None,
    ) -> dict[str, Any]:
        """Edit an account (Chart of accounts > Edit). Only the fields passed change; renaming or moving an account also
        renames it where transactions name it, as the app does."""
        current = await account_or_error(account_id)
        changes = compact({"name": name, "account_type": account_type, "detail_type": detail_type, "description": description,
                           "parent_id": parent_id, "account_number": account_number, "is_active": is_active})
        nothing_to_change(changes, "update_account")
        if name is not None:
            if not name.strip():
                raise ToolError("Argument 'name' cannot be blank.")
            changes["name"] = changes["display_name"] = name.strip()
        kind = _account_type(account_type) if account_type is not None else current.get("account_type")
        if account_type is not None:
            changes["account_type"] = kind
            changes["balance_type"] = "Balance Sheet" if kind in BALANCE_SHEET_TYPES else "Profit and Loss"
        if detail_type is not None:
            changes["detail_type"] = _detail_type(kind, detail_type) if kind in detail_types() else detail_type
        if parent_id is not None:
            if parent_id == 0:
                changes.update(parent_id=None, is_sub_account=False)
            else:
                if parent_id == account_id:
                    raise ToolError("An account cannot be its own parent (argument 'parent_id').")
                await account_or_error(parent_id, "parent_id")
                changes["is_sub_account"] = True
        if description is not None:
            changes["description"] = description.strip() or None
        updated = await client.patch(f"/accounts/{account_id}", changes)
        return result("updated", "Account", updated, id=account_id)

    @mcp.tool(annotations=destructive("Disconnect bank account"))
    async def disconnect_bank_account(account_id: Annotated[int, Field(description="Account connected to a bank feed.")]) -> dict[str, Any]:
        """Disconnect an account's bank feed (Banking > edit account > Disconnect this account): the account is no longer
        connected and its downloaded transactions still waiting for review are discarded (posted ones stay)."""
        account = await account_or_error(account_id)
        if not account.get("is_bank_connected"):
            raise ToolError(f"Account {account_id} ({account.get('name')}) is not connected to a bank feed.")
        done = await client.post(f"/accounts/{account_id}/disconnect") or {}
        return result("disconnected", "Account", done.get("account"), id=account_id,
                      removed_pending_transactions=done.get("removed_pending_transactions"))

    @mcp.tool(annotations=destructive("Update register transaction"))
    async def update_register_transaction(
        register_transaction_id: Annotated[int, Field(description="Register row id (from get_account_register).")],
        date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        ref_no: str | None = None,
        payee: str | None = None,
        memo: str | None = None,
        amount: Annotated[float | None, Field(description="New amount: written to the row's deposit column when the row is a "
                                                          "deposit, else to its payment column (as the register's Save does).")] = None,
        other_account_name: Annotated[str | None, Field(description="The row's other (category) account name.")] = None,
    ) -> dict[str, Any]:
        """Edit a register row inline (account register > click a row > Save). The linked transaction's date, payee, memo
        and amounts follow (its lines are rescaled to the new amount) and the account balance is recalculated."""
        row = await require_found(f"/accounts/register-transactions/{register_transaction_id}", "Register transaction",
                                  "register_transaction_id", register_transaction_id)
        changes = compact({"date": store.iso_date(date, "date"), "ref_no": ref_no, "payee": payee, "memo": memo,
                           "account_name": other_account_name})
        if amount is not None:
            if float(row.get("deposit") or 0) > 0:
                changes["deposit"] = float(amount)
            else:
                changes["payment"] = float(amount)
        nothing_to_change(changes, "update_register_transaction")
        for key in ("payee", "memo", "account_name"):
            if changes.get(key) == "":
                changes[key] = None
        updated = await client.patch(f"/accounts/register-transactions/{register_transaction_id}", changes)
        return result("updated", "Register transaction", updated, id=register_transaction_id)

    @mcp.tool(annotations=destructive("Delete register transaction"))
    async def delete_register_transaction(
        register_transaction_id: Annotated[int, Field(description="Register row id (from get_account_register).")],
    ) -> dict[str, Any]:
        """Delete a row of an account register (register row > Delete); the account balance is recalculated."""
        row = await require_found(f"/accounts/register-transactions/{register_transaction_id}", "Register transaction",
                                  "register_transaction_id", register_transaction_id)
        await client.delete(f"/accounts/register-transactions/{register_transaction_id}")
        return result("deleted", "Register transaction", {"id": register_transaction_id, "date": row.get("date"),
                                                          "payee": row.get("payee"), "account_name": row.get("account_name")})
