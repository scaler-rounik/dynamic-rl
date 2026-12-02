"""Purchase-side and other generic transactions saved through ``/api/transactions``: expenses, bills, checks,
delayed charges and credits; Pay bills; and the Expenses list with its row actions (category, void, delete).
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools import _sales
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, one_of, read_only, require_found, result
from quickbooks_mcp.tools._sales import SalesLine
from quickbooks_mcp.tools.customer_tools import customer_or_error
from quickbooks_mcp.tools.vendor_tools import vendor_or_error

EXPENSE_TYPES = ("all", "expense", "bill", "bill_payment", "check", "purchase_order", "vendor_credit",
                 "credit_card_payment", "recently_paid")
EXPENSE_DATES = ("all", "today", "yesterday", "this_week", "last_week", "this_month", "last_month", "this_quarter",
                 "last_quarter", "last_3_months", "last_6_months", "last_12_months", "year_to_date", "this_year", "last_year")
_TXN_LIST_FIELDS = ("id", "txn_type", "txn_number", "txn_date", "due_date", "payee_name", "vendor_id", "vendor_name",
                    "customer_id", "customer_name", "account_id", "category", "total", "balance_due", "status", "memo")


class CategoryLine(BaseModel):
    """A Category details line of an expense, bill or check."""

    account_id: Annotated[int, Field(description="Category: the expense (or other) account the line is booked to (list_accounts).")]
    amount: Annotated[float, Field(description="Line amount.")]
    description: str | None = None
    billable: Annotated[bool, Field(description="Billable to a customer.")] = False
    taxable: bool = False
    customer_id: Annotated[int | None, Field(description="Customer the line is for (billable expenses).")] = None


class ItemLine(BaseModel):
    """An Item details line of an expense, bill or check."""

    item_id: Annotated[int, Field(description="Product / service id (list_items).")]
    quantity: Annotated[float, Field(description="Quantity (default 1).")] = 1
    rate: Annotated[float | None, Field(description="Rate; default as the form fills it when the item is picked (expense and "
                                                    "check: the item's cost, else its price; bill: its price, else its cost).")] = None
    amount: Annotated[float | None, Field(description="Line amount; default quantity x rate.")] = None
    description: Annotated[str | None, Field(description="Default the item's description.")] = None
    billable: bool = False
    taxable: Annotated[bool | None, Field(description="Default: expense and check the item's taxable flag; bill false.")] = None
    customer_id: int | None = None


class BillPaymentLine(BaseModel):
    """The amount paid on one open bill."""

    bill_id: Annotated[int, Field(description="Bill transaction id (list_open_bills).")]
    amount: Annotated[float, Field(description="Amount paid on that bill (at most its open balance).")]


async def _purchase_lines(categories: list[CategoryLine] | None, items: list[ItemLine] | None,
                          *, price_first: bool = False) -> list[dict[str, Any]]:
    """The form's lines: category lines first (category = the account's name), then item lines (category = the item name)."""
    out: list[dict[str, Any]] = []
    names: dict[int, str] = {}

    async def customer_name(cid: int | None, where: str) -> str | None:
        if cid is None:
            return None
        if cid not in names:
            names[cid] = (await customer_or_error(cid, where)).get("display_name")
        return names[cid]

    for i, line in enumerate(categories or []):
        account = await _sales.account_name(line.account_id, f"category_lines[{i}].account_id")
        out.append(compact({"category": account, "description": line.description or None, "amount": round(float(line.amount), 2),
                            "billable": line.billable, "tax": line.taxable,
                            "customer_name": await customer_name(line.customer_id, f"category_lines[{i}].customer_id")}))
    for i, line in enumerate(items or []):
        item = await _sales.item_of(line.item_id, f"item_lines[{i}].item_id")
        order = ("sales_price", "cost") if price_first else ("cost", "sales_price")
        stored = next((item.get(key) for key in order if item.get(key) is not None), None)
        rate = line.rate if line.rate is not None else stored
        qty = line.quantity
        amount = line.amount if line.amount is not None else float(qty or 0) * float(rate or 0)
        taxable = line.taxable if line.taxable is not None else (False if price_first else item.get("taxable") is not False)
        description = line.description if line.description is not None else (item.get("description") or None)
        out.append(compact({"item_id": line.item_id, "category": item.get("name"), "description": description or None,
                            "quantity": qty or None, "unit_price": rate or None, "amount": round(float(amount), 2),
                            "billable": line.billable, "tax": taxable,
                            "customer_name": await customer_name(line.customer_id, f"item_lines[{i}].customer_id")}))
    for number, line in enumerate(out, start=1):
        line["line_number"] = number
        line.setdefault("billable", False)
        line.setdefault("tax", False)
    if not out:
        raise ToolError("Add at least one line: 'category_lines' or 'item_lines' (the form requires a line).")
    return out


def _due_from_terms(bill_date: str, terms: str | None) -> str:
    """The bill form's due date: Net N adds N days, Due on receipt (or any other term) keeps the bill date."""
    match = re.match(r"^Net\s+(\d+)$", (terms or "").strip(), re.I)
    return store.add_days(bill_date, int(match.group(1))) if match else bill_date


async def transaction_or_error(txn_id: int, arg: str = "transaction_id") -> dict[str, Any]:
    return await require_found(f"/transactions/{txn_id}", "Transaction", arg, txn_id)


async def _of_type(txn_id: int, types: tuple[str, ...], label: str) -> dict[str, Any]:
    txn = await transaction_or_error(txn_id)
    if txn.get("txn_type") not in types:
        raise ToolError(f"Transaction {txn_id} is a {txn.get('txn_type')}, not a {label} (argument 'transaction_id').")
    return txn


_PAY_FROM_TYPES = ("Bank", "Credit Card")


async def _pay_from_account(account_id: int | None) -> str:
    """The name of the account a bill payment is paid from, as the bill payment forms send it.

    The Bill payment form offers the Bank and Credit Card accounts of ``GET /api/accounts`` (sorted by name) and
    preselects the first whose name contains "checking", else the first of them. (Expenses > Pay bills offers the
    same accounts on this chart but preselects none.) The backend has no default of its own: with no account the
    payment would post no cash side at all.
    """
    if account_id is not None:
        account = await require_found(f"/accounts/{account_id}", "Account", "payment_account_id", account_id)
        if account.get("account_type") not in _PAY_FROM_TYPES:
            raise ToolError(f"Account {account_id} ({account.get('name')}) is a {account.get('account_type')} account; Pay bills "
                            "pays from a Bank or Credit Card account (argument 'payment_account_id').")
        return account.get("name")
    offered = [row for row in await store.fetch_rows("/accounts", "accounts") if row.get("account_type") in _PAY_FROM_TYPES]
    chosen = next((row for row in offered if "checking" in str(row.get("name") or "").lower()), offered[0] if offered else None)
    if chosen is None:
        raise ToolError("The chart of accounts has no Bank or Credit Card account to pay the bills from: create one "
                        "(create_account) and pass it as 'payment_account_id'.")
    return chosen.get("name")


def _stored_purchase_lines(txn: dict[str, Any]) -> list[dict[str, Any]]:
    keep = ("line_number", "item_id", "description", "quantity", "unit_price", "amount", "account_id", "category",
            "billable", "tax", "customer_id", "customer_name")
    return [{key: line.get(key) for key in keep} for line in txn.get("lines") or []]


def register(mcp: FastMCP) -> None:
    # ── reads ────────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List expense transactions"))
    async def list_expense_transactions(
        txn_type: Annotated[str, Field(description="all, expense, bill, bill_payment, check, purchase_order, vendor_credit, "
                                                   "credit_card_payment.")] = "all",
        date_filter: Annotated[str, Field(description="Relative to the workspace date: last_12_months (the page's default), "
                                                      "this_month, last_month, this_quarter, this_year, last_year, all, ...")] = "last_12_months",
        date_from: Annotated[str | None, Field(description="Custom range start YYYY-MM-DD (overrides date_filter).")] = None,
        date_to: Annotated[str | None, Field(description="Custom range end YYYY-MM-DD.")] = None,
        payee: Annotated[str | None, Field(description="Payee / vendor name (part of it).")] = None,
        category: Annotated[str | None, Field(description="Category / account name (part of it).")] = None,
        status: Annotated[str | None, Field(description="Status filter of the page, e.g. open, overdue, paid, voided.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Expenses > Expense transactions list: expenses, bills, bill payments, checks, purchase orders, vendor
        credits and card payments with date, type, number, payee, category, total, balance and status, newest first."""
        store.check_page(limit, offset)
        start, end = store.iso_date(date_from, "date_from"), store.iso_date(date_to, "date_to")
        params: dict[str, Any] = {"txn_type": one_of(txn_type, EXPENSE_TYPES, "txn_type"), "payee": payee,
                                  "category": category, "status": status, "sort_by": "txn_date", "sort_order": "desc"}
        if start or end:
            params.update(from_date=start, to_date=end, date_filter="all")
        else:
            params["date_filter"] = one_of(date_filter, EXPENSE_DATES, "date_filter")
        size = offset + limit
        params.update(page=1, page_size=min(size, 300))
        data = await store.fetch("/expense-transactions", **params) or {}
        rows = list(data.get("transactions") or [])[offset:offset + limit]
        total = int(data.get("total") or 0)
        return {"total": total, "count": len(rows), "offset": offset, "limit": limit,
                "has_more": offset + len(rows) < total, "items": rows}

    @mcp.tool(annotations=read_only("List transactions"))
    async def list_transactions(
        txn_type: Annotated[str | None, Field(description="Exact type: Bill, Expense, Check, Bill Payment, Delayed Charge, "
                                                          "Delayed Credit, Payment, Invoice, Journal, Deposit, Transfer, ...")] = None,
        status: Annotated[str | None, Field(description="Exact stored status, e.g. Open, Paid, Partial, Voided.")] = None,
        vendor_id: Annotated[int | None, Field(description="Only this vendor's transactions.")] = None,
        customer_id: Annotated[int | None, Field(description="Only this customer's transactions.")] = None,
        date_from: Annotated[str | None, Field(description="YYYY-MM-DD, inclusive.")] = None,
        date_to: Annotated[str | None, Field(description="YYYY-MM-DD, inclusive.")] = None,
        search: Annotated[str | None, Field(description="Part of the number, payee, memo or category.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """Every transaction of the books (the register of all types, as the forms' pickers read it), newest first,
        with type, number, dates, payee / customer / vendor, account, category, total, open balance and status. Use
        get_transaction for one transaction's lines."""
        start, end = store.iso_date(date_from, "date_from"), store.iso_date(date_to, "date_to")
        rows = await store.fetch_rows("/transactions", "transactions", txn_type=txn_type, status=status, vendor_id=vendor_id)

        def keep(row: dict[str, Any]) -> bool:
            day = str(row.get("txn_date") or "")[:10]
            if start and day < start:
                return False
            if end and day > end:
                return False
            return customer_id is None or row.get("customer_id") == customer_id

        return store.paginate(rows, search=search, search_columns=("txn_number", "payee_name", "memo", "category",
                                                                   "vendor_name", "customer_name"),
                              where=keep, order_by="txn_date DESC, id DESC", select=_TXN_LIST_FIELDS,
                              limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get transaction"))
    async def get_transaction(transaction_id: Annotated[int, Field(description="Transaction id.")]) -> dict[str, Any]:
        """One transaction of any type as its form loads it (bill, expense, check, delayed charge / credit, bill
        payment, journal, ...): header fields, payee / vendor / customer, account, total, balance, status, memo and every
        line (category or item, description, quantity, rate, amount, billable, customer)."""
        return await transaction_or_error(transaction_id)

    @mcp.tool(annotations=read_only("Open bills"))
    async def list_open_bills(
        vendor_id: Annotated[int | None, Field(description="Only this vendor's bills (the vendor's Pay bill page).")] = None,
    ) -> dict[str, Any]:
        """The bills Pay bills offers: every bill with an open balance (id, vendor, number, bill date, due date, total,
        open balance, status), oldest due first."""
        rows = await store.fetch_rows("/transactions", "transactions", txn_type="Bill", vendor_id=vendor_id)
        rows = [row for row in rows if float(row.get("balance_due") or 0) > 0]
        rows = store.sort_rows(rows, "due_date, id")
        fields = ("id", "txn_number", "payee_name", "vendor_id", "vendor_name", "txn_date", "due_date", "total",
                  "balance_due", "status", "memo")
        return {"total": len(rows), "open_balance": round(sum(float(r.get("balance_due") or 0) for r in rows), 2),
                "items": [{k: row.get(k) for k in fields} for row in rows]}

    # ── expense, check ───────────────────────────────────────────────────
    async def payee_name_of(vendor_id: int | None, customer_id: int | None, payee_name: str | None) -> tuple[str, int | None]:
        if vendor_id is not None:
            return (await vendor_or_error(vendor_id)).get("display_name"), vendor_id
        if customer_id is not None:
            return (await customer_or_error(customer_id)).get("display_name"), None
        name = (payee_name or "").strip()
        if not name:
            raise ToolError("A payee is required: pass 'vendor_id', 'customer_id' or 'payee_name'.")
        return name, None

    @mcp.tool(annotations=additive("Create expense"))
    async def create_expense(
        payment_account_id: Annotated[int, Field(description="Payment account the money came from: a bank or credit card account (list_accounts).")],
        category_lines: Annotated[list[CategoryLine] | None, Field(description="Category details lines.")] = None,
        item_lines: Annotated[list[ItemLine] | None, Field(description="Item details lines.")] = None,
        vendor_id: Annotated[int | None, Field(description="Payee: a vendor (or use customer_id / payee_name).")] = None,
        customer_id: Annotated[int | None, Field(description="Payee: a customer.")] = None,
        payee_name: Annotated[str | None, Field(description="Payee by name (matched to a vendor of that name by the app).")] = None,
        payment_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        payment_method_id: Annotated[int | None, Field(description="Payment method (list_payment_methods).")] = None,
        ref_no: Annotated[str | None, Field(description="Ref no.")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Record an expense (+ New > Expense > Save). The total is the sum of the lines; it is saved as type 'Expense',
        status 'Paid'. The payment account's balance and register move, and the category is the line's account (or
        '--Split--' for several)."""
        name, _ = await payee_name_of(vendor_id, customer_id, payee_name)
        account = await _sales.account_name(payment_account_id, "payment_account_id")
        await _sales.payment_method_name(payment_method_id)
        lines = await _purchase_lines(category_lines, item_lines)
        total = round(sum(line["amount"] for line in lines), 2)
        body = compact({"txn_type": "Expense", "txn_number": ref_no or None,
                        "txn_date": store.iso_date(payment_date, "payment_date") or await store.today_iso(),
                        "payee_name": name, "account_id": payment_account_id, "total": total, "subtotal": total,
                        "tax_amount": 0, "balance_due": 0, "status": "Paid", "memo": memo or None,
                        "payment_method_id": payment_method_id, "lines": lines})
        created = await client.post("/transactions", body) or {}
        return result("created", "Expense", created, transaction_id=created.get("id"), payment_account=account)

    @mcp.tool(annotations=additive("Write check"))
    async def write_check(
        bank_account_id: Annotated[int, Field(description="Bank account the check is drawn on (list_accounts, type Bank).")],
        category_lines: Annotated[list[CategoryLine] | None, Field(description="Category details lines.")] = None,
        item_lines: Annotated[list[ItemLine] | None, Field(description="Item details lines.")] = None,
        vendor_id: Annotated[int | None, Field(description="Payee: a vendor (or customer_id / payee_name).")] = None,
        customer_id: int | None = None,
        payee_name: str | None = None,
        payment_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        check_no: Annotated[str | None, Field(description="Check no.")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Write a check (+ New > Check > Save): type 'Check', status 'Paid', total = sum of the lines; the bank
        account's balance and register move."""
        name, _ = await payee_name_of(vendor_id, customer_id, payee_name)
        account = await store.fetch(f"/accounts/{bank_account_id}", missing_ok=True)
        if not isinstance(account, dict):
            raise ToolError(f"Account not found: no account with id {bank_account_id} (argument 'bank_account_id').")
        if account.get("account_type") != "Bank":
            raise ToolError(f"Account {bank_account_id} ({account.get('name')}) is not a bank account; a check is drawn on a Bank account.")
        lines = await _purchase_lines(category_lines, item_lines)
        total = round(sum(line["amount"] for line in lines), 2)
        body = compact({"txn_type": "Check", "txn_number": check_no or None,
                        "txn_date": store.iso_date(payment_date, "payment_date") or await store.today_iso(),
                        "payee_name": name, "account_id": bank_account_id, "total": total, "subtotal": total,
                        "tax_amount": 0, "balance_due": 0, "status": "Paid", "memo": memo or None, "lines": lines})
        created = await client.post("/transactions", body) or {}
        return result("created", "Check", created, transaction_id=created.get("id"))

    # ── bills ────────────────────────────────────────────────────────────
    @mcp.tool(annotations=additive("Create bill"))
    async def create_bill(
        vendor_id: Annotated[int, Field(description="Vendor the bill is from.")],
        category_lines: Annotated[list[CategoryLine] | None, Field(description="Category details lines.")] = None,
        item_lines: Annotated[list[ItemLine] | None, Field(description="Item details lines.")] = None,
        bill_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        terms: Annotated[str | None, Field(description="Terms used to work out the due date (default the vendor's terms); the "
                                                       "form does not store them.")] = None,
        due_date: Annotated[str | None, Field(description="YYYY-MM-DD; default from the terms (Net N), else the bill date.")] = None,
        bill_no: Annotated[str | None, Field(description="Bill no. (the vendor's invoice number).")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Enter a vendor bill (+ New > Bill > Save): type 'Bill', status 'Open', balance due = total = sum of the
        lines; it posts to Accounts Payable."""
        vendor = await vendor_or_error(vendor_id)
        lines = await _purchase_lines(category_lines, item_lines, price_first=True)
        total = round(sum(line["amount"] for line in lines), 2)
        day = store.iso_date(bill_date, "bill_date") or await store.today_iso()
        due = store.iso_date(due_date, "due_date") or _due_from_terms(day, terms if terms is not None else vendor.get("terms"))
        body = compact({"txn_type": "Bill", "txn_number": bill_no or None, "txn_date": day, "due_date": due,
                        "payee_name": vendor.get("display_name"), "vendor_id": vendor_id, "total": total,
                        "subtotal": total, "tax_amount": 0, "balance_due": total, "status": "Open" if total > 0 else "Paid",
                        "memo": memo or None, "lines": lines})
        created = await client.post("/transactions", body) or {}
        return result("created", "Bill", created, transaction_id=created.get("id"))

    @mcp.tool(annotations=destructive("Update bill"))
    async def update_bill(
        transaction_id: Annotated[int, Field(description="The bill's transaction id.")],
        category_lines: Annotated[list[CategoryLine] | None, Field(description="New category lines (with item_lines, replaces every line).")] = None,
        item_lines: Annotated[list[ItemLine] | None, Field(description="New item lines.")] = None,
        vendor_id: int | None = None,
        bill_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        due_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        bill_no: str | None = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Edit a bill and save it as the bill form does (the whole bill is sent again). The balance due keeps what was
        already paid (new total - paid) and the status follows it (Open / Partial / Paid)."""
        bill = await _of_type(transaction_id, ("Bill",), "bill")
        changes = compact({"category_lines": category_lines, "item_lines": item_lines, "vendor_id": vendor_id,
                           "bill_date": bill_date, "due_date": due_date, "bill_no": bill_no, "memo": memo})
        nothing_to_change(changes, "update_bill")
        lines = (await _purchase_lines(category_lines, item_lines, price_first=True)) if (category_lines is not None or item_lines is not None) \
            else _stored_purchase_lines(bill)
        total = round(sum(float(line.get("amount") or 0) for line in lines), 2)
        paid = float(bill.get("total") or 0) - float(bill.get("balance_due") or 0)
        balance = max(0.0, min(total, total - paid))
        vendor = await vendor_or_error(vendor_id) if vendor_id is not None else None
        status = "Paid" if balance <= 0 else ("Partial" if balance < total else "Open")
        body = compact({
            "txn_type": "Bill", "txn_number": bill_no if bill_no is not None else bill.get("txn_number"),
            "txn_date": store.iso_date(bill_date, "bill_date") or bill.get("txn_date"),
            "due_date": store.iso_date(due_date, "due_date") or bill.get("due_date"),
            "payee_name": vendor.get("display_name") if vendor else bill.get("payee_name"),
            "vendor_id": vendor_id if vendor_id is not None else bill.get("vendor_id"),
            "total": total, "subtotal": total, "tax_amount": 0, "balance_due": round(balance, 2), "status": status,
            "memo": memo if memo is not None else bill.get("memo"), "lines": lines,
        })
        if bill.get("account_id"):
            body["account_id"] = bill["account_id"]
        updated = await client.put(f"/transactions/{transaction_id}", body)
        return result("updated", "Bill", updated, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Delete bill"))
    async def delete_bill(transaction_id: Annotated[int, Field(description="The bill's transaction id.")]) -> dict[str, Any]:
        """Delete a bill (bill form > More > Delete): the bill, its lines and register rows are removed."""
        bill = await _of_type(transaction_id, ("Bill",), "bill")
        await client.delete(f"/transactions/{transaction_id}")
        return result("deleted", "Bill", {"transaction_id": transaction_id, "txn_number": bill.get("txn_number"),
                                          "payee_name": bill.get("payee_name"), "total": bill.get("total")})

    @mcp.tool(annotations=additive("Pay bills"))
    async def pay_bills(
        payments: Annotated[list[BillPaymentLine], Field(description="Bills to pay and the amount for each.")],
        payment_account_id: Annotated[int | None, Field(description="Bank or Credit Card account the payment comes from "
                                                                    "(list_accounts). Default: the account the Bill payment form "
                                                                    "preselects, the first Bank / Credit Card account by name "
                                                                    "whose name contains 'checking' (else the first of them).")] = None,
        payment_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        ref_no: Annotated[str | None, Field(description="Ref / starting check no.")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Pay one or more open bills (Pay bills > Schedule payment / Save): one 'Bill Payment' transaction for the sum,
        made out to the first paid bill's vendor and paid from the payment account (its register gets the row and its
        balance goes down); each bill's balance goes down (status Paid or Partial). The result names the account used."""
        real = [p for p in payments if p.amount > 0]
        if not real:
            raise ToolError("Give at least one bill with a positive amount in 'payments'.")
        first = None
        for index, item in enumerate(real):
            bill = await _of_type(item.bill_id, ("Bill",), "bill")
            if item.amount > float(bill.get("balance_due") or 0) + 0.005:
                raise ToolError(f"payments[{index}]: {item.amount:.2f} is more than the {float(bill.get('balance_due') or 0):.2f} "
                                f"still owed on bill {item.bill_id}.")
            first = first or bill
        account = await _pay_from_account(payment_account_id)
        body = {"payee_name": first.get("vendor_name") or first.get("payee_name") or "", "payment_account": account,
                "payment_date": store.iso_date(payment_date, "payment_date") or await store.today_iso(),
                "ref_no": ref_no or None, "memo": memo or None,
                "payments": [{"bill_id": p.bill_id, "amount": round(p.amount, 2)} for p in real]}
        created = await client.post("/bill-payments", body) or {}
        return result("created", "Bill payment", created, transaction_id=created.get("id"),
                      updated_bills=created.get("updated_bills"), payment_account=account)

    # ── delayed charges and credits ──────────────────────────────────────
    async def delayed_body(kind: str, customer: dict[str, Any], lines: list[dict[str, Any]], day: str, memo: str | None) -> dict[str, Any]:
        total = round(sum(line["amount"] for line in lines), 2)
        return {"txn_type": kind, "txn_date": day, "customer_id": customer["id"], "payee_name": customer.get("display_name"),
                "subtotal": total, "tax_amount": 0, "total": total, "balance_due": total, "status": "Open",
                "memo": memo or None,
                "lines": [{"line_number": i + 1, "item_id": line["item_id"], "description": line.get("description"),
                           "quantity": line["quantity"], "unit_price": line["unit_price"], "amount": line["amount"],
                           "tax": bool(line.get("taxable"))} for i, line in enumerate(lines)]}

    @mcp.tool(annotations=additive("Create delayed charge or credit"))
    async def create_delayed_transaction(
        kind: Annotated[Literal["Delayed Charge", "Delayed Credit"], Field(description="Delayed Charge (+ New > Delayed charge) "
                                                                                      "or Delayed Credit.")],
        customer_id: Annotated[int, Field(description="Customer id.")],
        lines: Annotated[list[SalesLine], Field(description="Product / service lines (at least one).")],
        txn_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Record a delayed charge or delayed credit (unbilled income, added to a later invoice): status 'Open', total and
        balance = sum of the lines; the app numbers it per type."""
        customer = await customer_or_error(customer_id)
        resolved = await _sales.resolve_lines(lines)
        body = await delayed_body(kind, customer, resolved, store.iso_date(txn_date, "txn_date") or await store.today_iso(), memo)
        created = await client.post("/transactions", body) or {}
        return result("created", kind, created, transaction_id=created.get("id"))

    @mcp.tool(annotations=destructive("Update delayed charge or credit"))
    async def update_delayed_transaction(
        transaction_id: Annotated[int, Field(description="The delayed charge's or credit's transaction id.")],
        lines: Annotated[list[SalesLine] | None, Field(description="New lines; replaces every line.")] = None,
        txn_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Edit a delayed charge or credit and save it as its form does (the whole transaction is sent again, total and
        balance = sum of the lines, status Open)."""
        txn = await _of_type(transaction_id, ("Delayed Charge", "Delayed Credit"), "delayed charge or credit")
        changes = compact({"lines": lines, "txn_date": txn_date, "memo": memo})
        nothing_to_change(changes, "update_delayed_transaction")
        if lines is not None:
            resolved = await _sales.resolve_lines(lines)
        else:
            resolved = [{"item_id": l.get("item_id"), "description": l.get("description"), "quantity": float(l.get("quantity") or 0),
                         "unit_price": float(l.get("unit_price") or 0), "amount": float(l.get("amount") or 0),
                         "taxable": bool(l.get("tax"))} for l in txn.get("lines") or []]
        customer = {"id": txn.get("customer_id"), "display_name": txn.get("payee_name") or txn.get("customer_name")}
        body = await delayed_body(txn["txn_type"], customer, resolved,
                                  store.iso_date(txn_date, "txn_date") or txn.get("txn_date"),
                                  memo if memo is not None else txn.get("memo"))
        updated = await client.put(f"/transactions/{transaction_id}", body)
        return result("updated", txn["txn_type"], updated, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Delete delayed charge or credit"))
    async def delete_delayed_transaction(transaction_id: Annotated[int, Field(description="The delayed charge's or credit's transaction id.")]) -> dict[str, Any]:
        """Delete a delayed charge or credit (its form's Delete): the transaction and its lines are removed."""
        txn = await _of_type(transaction_id, ("Delayed Charge", "Delayed Credit"), "delayed charge or credit")
        await client.delete(f"/transactions/{transaction_id}")
        return result("deleted", txn["txn_type"], {"transaction_id": transaction_id, "txn_number": txn.get("txn_number")})

    # ── Expenses list row actions ────────────────────────────────────────
    @mcp.tool(annotations=destructive("Change expense category"))
    async def update_expense_category(
        transaction_id: Annotated[int, Field(description="Transaction id from list_expense_transactions.")],
        category_account_id: Annotated[int, Field(description="The new category account (list_accounts).")],
    ) -> dict[str, Any]:
        """Change the category of a row on the Expenses list (the inline Category cell): the transaction's category is set
        to the account's name."""
        await transaction_or_error(transaction_id)
        name = await _sales.account_name(category_account_id, "category_account_id")
        updated = await client.patch(f"/expense-transactions/{transaction_id}", {"category": name})
        return result("updated", "Expense transaction", updated, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Void expense transaction"))
    async def void_expense_transaction(transaction_id: Annotated[int, Field(description="Transaction id from list_expense_transactions.")]) -> dict[str, Any]:
        """Void an expense, check, bill or bill payment from the Expenses list (row menu > Void): status 'Voided', total
        and balance 0, the account balance given back (voiding a bill payment reopens the bills it paid)."""
        txn = await transaction_or_error(transaction_id)
        if str(txn.get("status") or "").lower() == "voided":
            raise ToolError(f"Transaction {transaction_id} is already voided.")
        voided = await client.post(f"/expense-transactions/{transaction_id}/void")
        return result("voided", txn.get("txn_type") or "Transaction", voided, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Delete expense transaction"))
    async def delete_expense_transaction(transaction_id: Annotated[int, Field(description="Transaction id from list_expense_transactions.")]) -> dict[str, Any]:
        """Delete an expense, check or other row of the Expenses list (row menu > Delete): the transaction and its register
        rows are removed and the account balance given back."""
        txn = await transaction_or_error(transaction_id)
        deleted = await client.delete(f"/expense-transactions/{transaction_id}")
        return result("deleted", txn.get("txn_type") or "Transaction",
                      {"transaction_id": transaction_id, "txn_type": txn.get("txn_type"), "payee_name": txn.get("payee_name")},
                      backend=deleted)
