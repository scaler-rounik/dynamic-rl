"""Recurring transaction templates (Accounting > Recurring transactions) and the Reminders list."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools import _sales
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, one_of, read_only, require_found, result
from quickbooks_mcp.tools.customer_tools import customer_or_error
from quickbooks_mcp.tools.vendor_tools import vendor_or_error

# Transaction type -> whose name the template carries (txnTypeConfigs.ts).
TXN_TYPES = {
    "Bill": "vendor", "Check": "vendor", "Expense": "vendor", "Invoice": "customer", "Estimate": "customer",
    "Sales Receipt": "customer", "Credit Memo": "customer", "Refund": "customer", "Deposit": "vendor",
    "Journal Entry": "vendor", "Transfer": "vendor", "Payment": "customer", "Vendor Credit": "vendor",
    "Purchase Order": "vendor", "Non-Posting Charge": "customer", "Non-Posting Credit": "customer",
    "Credit Card Credit": "vendor",
}
TEMPLATE_TYPES = ("Scheduled", "Reminder", "Unscheduled")
UNITS = {"Daily": "Day", "Weekly": "Week", "Monthly": "Month", "Yearly": "Year"}


class TemplateCategoryLine(BaseModel):
    """A category line of the template."""

    account_id: Annotated[int, Field(description="Category account (list_accounts).")]
    amount: float
    description: str | None = None


class TemplateItemLine(BaseModel):
    """A product / service line of the template."""

    item_id: Annotated[int, Field(description="Product / service (list_items).")]
    quantity: float | None = None
    rate: float | None = None
    amount: Annotated[float | None, Field(description="Default quantity x rate.")] = None
    description: str | None = None


def interval_label(interval_type: str, every: int) -> str:
    """The template form's interval text: 'Every Month', 'Every 2 Weeks', ..."""
    unit = UNITS[interval_type]
    count = max(int(every or 1), 1)
    return f"Every {unit}" if count == 1 else f"Every {count} {unit}s"


async def _lines_json(categories: list[TemplateCategoryLine] | None, items: list[TemplateItemLine] | None) -> tuple[str, float]:
    """The form's lines_json ({categoryLines, itemLines} with the form's own row shape) and its total."""
    cat_rows, item_rows, total = [], [], 0.0
    for index, line in enumerate(categories or [], start=1):
        name = await _sales.account_name(line.account_id, f"category_lines[{index - 1}].account_id")
        cat_rows.append({"id": index, "category": name, "description": line.description or "",
                         "amount": f"{line.amount:.2f}", "billable": False, "tax": False, "customer": ""})
        total += float(line.amount)
    for index, line in enumerate(items or [], start=1):
        item = await _sales.item_of(line.item_id, f"item_lines[{index - 1}].item_id")
        rate = line.rate if line.rate is not None else float(item.get("sales_price") or item.get("cost") or 0)
        amount = line.amount if line.amount is not None else float(line.quantity or 0) * float(rate or 0)
        item_rows.append({"id": index, "productService": item.get("name"), "description": line.description or "",
                          "qty": "" if line.quantity is None else str(line.quantity), "rate": f"{rate:.2f}" if rate else "",
                          "amount": f"{amount:.2f}", "billable": False, "tax": False, "customer": ""})
        total += float(amount)
    return json.dumps({"categoryLines": cat_rows, "itemLines": item_rows}), round(total, 2)


async def template_or_error(template_id: int) -> dict[str, Any]:
    return await require_found(f"/recurring-transactions/{template_id}", "Recurring template", "template_id", template_id)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List recurring templates"))
    async def list_recurring_transactions(
        template_type: Annotated[str | None, Field(description="Scheduled, Reminder or Unscheduled.")] = None,
        txn_type: Annotated[str | None, Field(description="Transaction type, e.g. Bill, Invoice, Expense.")] = None,
        search: Annotated[str | None, Field(description="Part of the template name or customer / vendor.")] = None,
    ) -> dict[str, Any]:
        """Recurring transaction templates: name, type, transaction type, interval, previous / next date ('Paused' when
        paused), customer / vendor, amount and memo."""
        rows = await store.fetch_rows("/recurring-transactions", "recurring_transactions")
        page = store.paginate(rows, search=search, search_columns=("template_name", "customer_vendor"),
                              filters={"type": template_type, "txn_type": txn_type}, limit=200)
        return {"total": page["total"], "items": page["items"], **({"note": page["note"]} if "note" in page else {})}

    @mcp.tool(annotations=read_only("Get recurring template"))
    async def get_recurring_transaction(template_id: Annotated[int, Field(description="Recurring template id.")]) -> dict[str, Any]:
        """One recurring template with every field, its lines decoded from the stored lines_json."""
        row = await template_or_error(template_id)
        try:
            lines = json.loads(row.get("lines_json") or "null")
        except ValueError:
            lines = None
        return {**row, "lines": lines}

    @mcp.tool(annotations=read_only("Recurring reminders"))
    async def list_recurring_reminders(
        txn_type: Annotated[str | None, Field(description="Only this transaction type.")] = None,
    ) -> dict[str, Any]:
        """The Reminders list: Reminder-type templates due to be created, oldest transaction date first."""
        rows = await store.fetch_rows("/recurring-transactions/reminders", "reminders", txn_type=txn_type)
        return {"total": len(rows), "items": rows}

    async def entity_name(txn_type: str, customer_id: int | None, vendor_id: int | None) -> str | None:
        kind = TXN_TYPES[txn_type]
        if customer_id is not None and vendor_id is not None:
            raise ToolError("Give 'customer_id' or 'vendor_id', not both.")
        if customer_id is not None:
            if kind != "customer":
                raise ToolError(f"A {txn_type} template is for a vendor: pass 'vendor_id'.")
            return (await customer_or_error(customer_id)).get("display_name")
        if vendor_id is not None:
            if kind != "vendor":
                raise ToolError(f"A {txn_type} template is for a customer: pass 'customer_id'.")
            return (await vendor_or_error(vendor_id)).get("display_name")
        return None

    @mcp.tool(annotations=additive("Create recurring template"))
    async def create_recurring_transaction(
        template_name: Annotated[str, Field(description="Template name.")],
        txn_type: Annotated[str, Field(description="Bill, Check, Expense, Invoice, Estimate, Sales Receipt, Credit Memo, Refund, "
                                                   "Deposit, Journal Entry, Transfer, Payment, Vendor Credit, Purchase Order, "
                                                   "Non-Posting Charge, Non-Posting Credit or Credit Card Credit.")],
        template_type: Annotated[str, Field(description="Scheduled (created automatically), Reminder or Unscheduled.")] = "Scheduled",
        interval_type: Annotated[Literal["Daily", "Weekly", "Monthly", "Yearly"], Field(description="Repeat unit.")] = "Monthly",
        every: Annotated[int, Field(description="Repeat every N units (Every 2 Months ...).")] = 1,
        start_date: Annotated[str | None, Field(description="Next / start date YYYY-MM-DD (stored MM/DD/YYYY, as the form does).")] = None,
        customer_id: Annotated[int | None, Field(description="Customer (for customer transaction types).")] = None,
        vendor_id: Annotated[int | None, Field(description="Vendor (for vendor transaction types).")] = None,
        category_lines: Annotated[list[TemplateCategoryLine] | None, Field(description="Category lines.")] = None,
        item_lines: Annotated[list[TemplateItemLine] | None, Field(description="Product / service lines.")] = None,
        terms: str | None = None,
        memo: str | None = None,
        mailing_address: str | None = None,
    ) -> dict[str, Any]:
        """Create a recurring template (Recurring transactions > New > Save template). Its amount is the sum of its lines,
        as the form computes it."""
        kind = one_of(txn_type, tuple(TXN_TYPES), "txn_type")
        name = await entity_name(kind, customer_id, vendor_id)
        lines_json, total = await _lines_json(category_lines, item_lines)
        start = store.iso_date(start_date, "start_date")
        body = {"template_name": template_name.strip() or "Untitled", "type": one_of(template_type, TEMPLATE_TYPES, "template_type"),
                "txn_type": kind, "interval": interval_label(interval_type, every), "previous_date": None,
                "next_date": store.us_date(start) if start else None, "customer_vendor": name, "amount": total,
                "terms": terms or None, "memo": memo or None, "mailing_address": mailing_address or None,
                "lines_json": lines_json}
        created = await client.post("/recurring-transactions", body) or {}
        return result("created", "Recurring template", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update recurring template"))
    async def update_recurring_transaction(
        template_id: Annotated[int, Field(description="Recurring template id.")],
        template_name: str | None = None,
        template_type: Annotated[str | None, Field(description="Scheduled, Reminder or Unscheduled.")] = None,
        interval_type: Literal["Daily", "Weekly", "Monthly", "Yearly"] | None = None,
        every: int | None = None,
        start_date: Annotated[str | None, Field(description="Next date YYYY-MM-DD.")] = None,
        customer_id: int | None = None,
        vendor_id: int | None = None,
        category_lines: Annotated[list[TemplateCategoryLine] | None, Field(description="New category lines (with item_lines, "
                                                                                       "replaces the lines and the amount).")] = None,
        item_lines: list[TemplateItemLine] | None = None,
        terms: str | None = None,
        memo: str | None = None,
        mailing_address: str | None = None,
    ) -> dict[str, Any]:
        """Edit a recurring template and save it as the template form does (the whole template is sent again; the form
        clears the previous date). A paused template must be resumed first."""
        current = await template_or_error(template_id)
        changes = compact({"template_name": template_name, "template_type": template_type, "interval_type": interval_type,
                           "every": every, "start_date": start_date, "customer_id": customer_id, "vendor_id": vendor_id,
                           "category_lines": category_lines, "item_lines": item_lines, "terms": terms, "memo": memo,
                           "mailing_address": mailing_address})
        nothing_to_change(changes, "update_recurring_transaction")
        if current.get("next_date") == "Paused":
            raise ToolError("This template is paused; resume it (resume_recurring_transaction) before editing it.")
        kind = current.get("txn_type") or "Bill"
        if interval_type is not None or every is not None:
            stored = str(current.get("interval") or "Every Month")
            unit = next((key for key, value in UNITS.items() if value.lower() in stored.lower()), "Monthly")
            digits = "".join(ch for ch in stored if ch.isdigit())
            interval = interval_label(interval_type or unit, every if every is not None else int(digits or 1))
        else:
            interval = current.get("interval")
        if category_lines is not None or item_lines is not None:
            lines_json, total = await _lines_json(category_lines, item_lines)
        else:
            lines_json, total = current.get("lines_json"), float(current.get("amount") or 0)
        name = await entity_name(kind, customer_id, vendor_id) if (customer_id is not None or vendor_id is not None) \
            else current.get("customer_vendor")
        start = store.iso_date(start_date, "start_date")
        body = {"template_name": (template_name if template_name is not None else current.get("template_name") or "").strip() or "Untitled",
                "type": one_of(template_type, TEMPLATE_TYPES, "template_type") or current.get("type"), "txn_type": kind,
                "interval": interval, "previous_date": None,
                "next_date": store.us_date(start) if start else current.get("next_date"), "customer_vendor": name,
                "amount": total, "terms": terms if terms is not None else current.get("terms"),
                "memo": memo if memo is not None else current.get("memo"),
                "mailing_address": mailing_address if mailing_address is not None else current.get("mailing_address"),
                "lines_json": lines_json}
        updated = await client.put(f"/recurring-transactions/{template_id}", body)
        return result("updated", "Recurring template", updated, id=template_id)

    @mcp.tool(annotations=destructive("Delete recurring template"))
    async def delete_recurring_transaction(template_id: Annotated[int, Field(description="Recurring template id.")]) -> dict[str, Any]:
        """Delete a recurring template (row menu > Delete)."""
        row = await template_or_error(template_id)
        await client.delete(f"/recurring-transactions/{template_id}")
        return result("deleted", "Recurring template", {"id": template_id, "template_name": row.get("template_name")})

    @mcp.tool(annotations=destructive("Pause recurring template"))
    async def pause_recurring_transaction(template_id: Annotated[int, Field(description="Recurring template id.")]) -> dict[str, Any]:
        """Pause a recurring template (row menu > Pause): its next date shows 'Paused' until it is resumed."""
        row = await template_or_error(template_id)
        if row.get("next_date") == "Paused":
            raise ToolError("This template is already paused.")
        updated = await client.post(f"/recurring-transactions/{template_id}/pause")
        return result("paused", "Recurring template", updated, id=template_id)

    @mcp.tool(annotations=destructive("Resume recurring template"))
    async def resume_recurring_transaction(template_id: Annotated[int, Field(description="Recurring template id.")]) -> dict[str, Any]:
        """Resume a paused recurring template (row menu > Resume): its next date comes back."""
        row = await template_or_error(template_id)
        if row.get("next_date") != "Paused":
            raise ToolError("This template is not paused.")
        updated = await client.post(f"/recurring-transactions/{template_id}/resume")
        return result("resumed", "Recurring template", updated, id=template_id)

    @mcp.tool(annotations=destructive("Skip next occurrence"))
    async def skip_recurring_transaction(template_id: Annotated[int, Field(description="Recurring template id.")]) -> dict[str, Any]:
        """Skip the next occurrence of a recurring template (row menu > Skip next date): the next date moves forward by one
        interval."""
        row = await template_or_error(template_id)
        if row.get("next_date") in (None, "", "Paused"):
            raise ToolError("This template is paused or has no next date; there is nothing to skip.")
        updated = await client.post(f"/recurring-transactions/{template_id}/skip")
        return result("skipped", "Recurring template", updated, id=template_id)

    @mcp.tool(annotations=destructive("Create or skip reminders"))
    async def process_recurring_reminders(
        template_ids: Annotated[list[int], Field(description="Reminder templates to act on (list_recurring_reminders).")],
        action: Annotated[Literal["create", "skip"], Field(description="create: post each template's transaction now; skip: move "
                                                                       "its date forward one interval.")],
    ) -> dict[str, Any]:
        """Run the Reminders list's batch action on selected reminders: Create posts a real transaction from each template
        (then advances it), Skip advances each one. Templates that cannot be processed are reported in `failed`."""
        if not template_ids:
            raise ToolError("'template_ids' must not be empty.")
        done = await client.post("/recurring-transactions/reminders/batch", {"ids": list(dict.fromkeys(template_ids)),
                                                                             "action": action}) or {}
        return result("processed", "Reminders", done)
