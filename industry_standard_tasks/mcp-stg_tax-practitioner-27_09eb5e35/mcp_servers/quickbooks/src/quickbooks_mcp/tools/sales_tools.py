"""Sales documents: the Sales transactions list and drawer, invoices, estimates, credit memos, refund receipts
and sales receipts, plus the list's row actions (status, void, delete).

Every sales document is addressed by its transaction id: the id the Sales transactions list, the global
search and the customer's transaction tab show, and the one the forms open (``?txnId=``). Results also carry
the document's own id (``invoice_id``, ``estimate_id`` ...).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools import _sales
from quickbooks_mcp.tools._common import (
    additive,
    compact,
    destructive,
    nothing_to_change,
    one_of,
    path_text,
    read_only,
    require_found,
    result,
)
from quickbooks_mcp.tools._sales import DiscountType, SalesLine
from quickbooks_mcp.tools.customer_tools import customer_or_error

TXN_TYPES = ("all", "invoices", "estimates", "credit_memos", "sales_receipts", "unbilled_income", "money_received",
             "recently_paid", "change_orders")
DATE_FILTERS = ("all", "today", "yesterday", "this_week", "last_week", "this_month", "last_month", "last_30_days",
                "this_quarter", "last_quarter", "last_3_months", "last_6_months", "last_12_months", "year_to_date",
                "this_year", "last_year")
STATUS_FILTERS = ("all", "open", "overdue", "not_due", "paid", "unpaid", "not_deposited", "deposited", "pending",
                  "accepted", "closed", "converted", "declined", "expired", "voided")
SORT_FIELDS = ("txn_date", "type", "no", "customer", "method", "memo", "due_date", "balance", "amount", "status")
ROW_STATUSES = ("Open", "Overdue", "Paid", "Pending", "Accepted", "Closed", "Converted", "Declined", "Expired", "Voided")
DELIVERY = ("Print later", "Send later", "None", "Email")
ESTIMATE_STATUSES = ("Pending", "Accepted", "Converted", "Declined", "Closed")
NOTE_DEFAULT = "Thank you for your business and have a great day!"


async def sales_txn(txn_id: int, arg: str = "transaction_id") -> dict[str, Any]:
    return await require_found(f"/sales/transactions/{txn_id}", "Sales transaction", arg, txn_id)


async def _doc(path: str, label: str, txn_id: int, expected: tuple[str, ...]) -> dict[str, Any]:
    detail = await sales_txn(txn_id)
    if detail.get("txn_type") not in expected:
        raise ToolError(f"Transaction {txn_id} is a {detail.get('txn_type')}, not a {label.lower()} "
                        f"(argument 'transaction_id').")
    doc = await store.fetch(path.format(txn_id=txn_id), missing_ok=True)
    if not isinstance(doc, dict):
        raise ToolError(f"{label} not found for transaction {txn_id} (argument 'transaction_id').")
    return doc


def _stored_lines(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """A document's saved lines in the shape the totals helpers use (as the form reloads them)."""
    out = []
    for line in doc.get("lines") or []:
        out.append({
            "line_type": line.get("line_type") or "item", "item_id": line.get("item_id"),
            "item_name": line.get("item_name"), "sku": line.get("sku"), "description": line.get("description"),
            "quantity": float(line.get("quantity") or 0), "unit_price": float(line.get("unit_price") or 0),
            "amount": float(line.get("amount") or 0), "service_date": line.get("service_date"),
            "text": line.get("text"), "taxable": bool(line.get("tax")),
        })
    return out


def _disc(kind: str | None, form: str) -> str:
    if kind in (None, "percent"):
        return "percent"
    return "value" if form == "sales_receipt" else "dollar"


def _disc_back(stored: str | None) -> str:
    return "percent" if (stored or "percent") == "percent" else "amount"


def register(mcp: FastMCP) -> None:
    # ── reads ────────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List sales transactions"))
    async def list_sales_transactions(
        txn_type: Annotated[str, Field(description="all, invoices, estimates, credit_memos, sales_receipts, unbilled_income "
                                                   "(delayed charges / credits), money_received (payments), recently_paid.")] = "all",
        date_filter: Annotated[str, Field(description="Relative to the workspace date: all, this_month, last_month, last_30_days, "
                                                      "this_quarter, last_quarter, last_3_months (the page's default), last_6_months, "
                                                      "last_12_months, year_to_date, this_year, last_year, today, ...")] = "last_3_months",
        date_from: Annotated[str | None, Field(description="Custom range start YYYY-MM-DD (overrides date_filter).")] = None,
        date_to: Annotated[str | None, Field(description="Custom range end YYYY-MM-DD.")] = None,
        customer_id: Annotated[int | None, Field(description="Only this customer's transactions (the customer page's list).")] = None,
        status: Annotated[str | None, Field(description="open, overdue, not_due, paid, unpaid, not_deposited, deposited, pending, "
                                                        "accepted, closed, converted, declined, expired, voided.")] = None,
        delivery_method: Annotated[str | None, Field(description="print_later, send_later or none.")] = None,
        sort_by: Annotated[str, Field(description="txn_date, type, no, customer, due_date, balance, amount or status.")] = "txn_date",
        sort_dir: Annotated[Literal["asc", "desc"], Field(description="Sort direction.")] = "desc",
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Sales > All sales list: invoices, payments, estimates, credit memos, sales receipts, refunds and delayed
        charges / credits with date, type, number, customer, memo, due date, balance, total and status. The id of a
        row is its transaction id, which the get_* / update_* / void / delete tools take."""
        store.check_page(limit, offset)
        start, end = store.iso_date(date_from, "date_from"), store.iso_date(date_to, "date_to")
        params: dict[str, Any] = {
            "txn_type": one_of(txn_type, TXN_TYPES, "txn_type"),
            "customer_id": customer_id,
            "status": one_of(status, STATUS_FILTERS, "status"),
            "delivery_method": one_of(delivery_method, ("print_later", "send_later", "none", "any"), "delivery_method"),
            "sort_field": one_of(sort_by, SORT_FIELDS, "sort_by"), "sort_dir": sort_dir,
        }
        if start or end:
            params.update(date_filter="custom", start_date=start, end_date=end)
        else:
            params["date_filter"] = one_of(date_filter, DATE_FILTERS, "date_filter")
        if offset % limit == 0:
            params.update(page=offset // limit + 1, page_size=limit)
            data = await store.fetch("/sales/transactions", **params) or {}
            rows = list(data.get("transactions") or [])
        else:
            params.update(page=1, page_size=offset + limit)
            data = await store.fetch("/sales/transactions", **params) or {}
            rows = list(data.get("transactions") or [])[offset:offset + limit]
        total = int(data.get("total") or 0)
        return {"total": total, "count": len(rows), "offset": offset, "limit": limit,
                "has_more": offset + len(rows) < total, "items": rows,
                "page_total_amount": round(sum(float(r.get("total") or 0) for r in rows), 2)}

    @mcp.tool(annotations=read_only("Sales transactions summary"))
    async def get_sales_summary() -> dict[str, Any]:
        """The money bar of the Sales transactions page: estimates, unbilled income, overdue invoices, open invoices
        and recently paid (amounts and counts), plus the invoices page's unpaid / paid / deposited totals."""
        summary = await store.fetch("/sales/transactions/summary") or {}
        invoices = await store.fetch("/invoices/summary") or {}
        return {"sales": summary, "invoices": invoices}

    @mcp.tool(annotations=read_only("Get sales transaction"))
    async def get_sales_transaction(transaction_id: Annotated[int, Field(description="Transaction id (from list_sales_transactions).")]) -> dict[str, Any]:
        """Any sales transaction as its drawer shows it (works for payments, delayed charges / credits and every
        other sales type): type, number, dates, customer and contact details, status, memo, total, balance, delivery
        and sent details, lines, the payments linked to an invoice and the invoice a delayed charge / estimate was
        converted into. Use get_invoice / get_estimate / ... for the full form of a document."""
        return await sales_txn(transaction_id)

    @mcp.tool(annotations=read_only("Get invoice"))
    async def get_invoice(
        transaction_id: Annotated[int | None, Field(description="The invoice's transaction id.")] = None,
        invoice_number: Annotated[str | None, Field(description="Or the invoice number, e.g. '1505'.")] = None,
    ) -> dict[str, Any]:
        """One invoice as the invoice form shows it: customer, bill-to / ship-to, number, terms, dates, status, lines,
        subtotal, discount, tax, shipping, total, deposit, balance due, messages, and the payments applied to it."""
        if (transaction_id is None) == (invoice_number is None):
            raise ToolError("Give exactly one of 'transaction_id' or 'invoice_number'.")
        if invoice_number is not None:
            number = path_text(invoice_number.strip(), "invoice_number", "Invoice")
            found = await store.fetch(f"/invoices/by-number/{number}", missing_ok=True)
            if not isinstance(found, dict) or found.get("id") is None:
                raise ToolError(f"Invoice not found: no invoice numbered {invoice_number!r} (argument 'invoice_number').")
            match = await store.fetch(f"/invoices/{found['id']}", missing_ok=True)
            transaction_id = (match or {}).get("transaction_id") or found["id"]
        invoice = await _doc("/invoices/by-transaction/{txn_id}", "Invoice", int(transaction_id), ("Invoice",))
        detail = await sales_txn(int(transaction_id))
        return {**invoice, "invoice_id": invoice.get("id"), "linked_payments": detail.get("linked_payments") or []}

    @mcp.tool(annotations=read_only("Get estimate"))
    async def get_estimate(transaction_id: Annotated[int, Field(description="The estimate's transaction id.")]) -> dict[str, Any]:
        """One estimate as the estimate form shows it: customer, number, estimate and expiration date, status,
        accepted by / date, lines, subtotal, discount, tax, total and messages."""
        doc = await _doc("/estimates/by-transaction/{txn_id}", "Estimate", transaction_id, ("Estimate",))
        return {**doc, "estimate_id": doc.get("id")}

    @mcp.tool(annotations=read_only("Get credit memo"))
    async def get_credit_memo(transaction_id: Annotated[int, Field(description="The credit memo's transaction id.")]) -> dict[str, Any]:
        """One credit memo as its form shows it: customer, number, date, status (Applied / Unapplied), lines, totals,
        the unapplied balance, and the payments / invoices it was applied to."""
        doc = await _doc("/credit-memos/by-transaction/{txn_id}", "Credit memo", transaction_id, ("Credit Memo",))
        out = {**doc, "credit_memo_id": doc.get("id")}
        linked = await store.fetch(f"/credit-memos/{doc.get('id')}/linked-payments", missing_ok=True)
        if linked is not None:
            out["linked_payments"] = linked
        return out

    @mcp.tool(annotations=read_only("Get refund receipt"))
    async def get_refund_receipt(transaction_id: Annotated[int, Field(description="The refund receipt's transaction id.")]) -> dict[str, Any]:
        """One refund receipt as its form shows it: customer, number, date, payment method, refund-from account,
        check no., lines and totals."""
        doc = await _doc("/refund-receipts/by-transaction/{txn_id}", "Refund receipt", transaction_id, ("Refund", "Refund Receipt"))
        return {**doc, "refund_receipt_id": doc.get("id")}

    @mcp.tool(annotations=read_only("Get sales receipt"))
    async def get_sales_receipt(transaction_id: Annotated[int, Field(description="The sales receipt's transaction id.")]) -> dict[str, Any]:
        """One sales receipt as its form shows it: customer, number, date, payment method, deposit-to account,
        reference no., lines, totals, amount received and messages."""
        doc = await _doc("/sales-receipts/by-transaction/{txn_id}", "Sales receipt", transaction_id, ("Sales Receipt",))
        return {**doc, "sales_receipt_id": doc.get("id")}

    # ── invoices ─────────────────────────────────────────────────────────
    async def invoice_payload(customer: dict[str, Any], lines: list[dict[str, Any]], values: dict[str, Any]) -> dict[str, Any]:
        tax_name, tax_percent = values["tax"]
        totals = _sales.invoice_totals(
            lines, discount_value=values["discount_value"], discount_type=values["discount_kind"],
            tax_percent=tax_percent, manual_override=values["manual_override"], manual_rate=values["manual_rate"],
            manual_amount=values["manual_amount"], shipping=values["shipping"], deposit=values["deposit"])
        return {
            "customer_id": customer["id"], "customer_name": customer.get("display_name"),
            "customer_email": values.get("customer_email", customer.get("email") or ""),
            "bill_to": values.get("bill_to", customer.get("billing_address") or ""),
            "ship_to": values.get("ship_to"), "ship_via": values.get("ship_via"),
            "shipping_date": values.get("shipping_date"), "tracking_no": values.get("tracking_no"),
            "invoice_number": values.get("invoice_number") or None, "terms": values.get("terms") or None,
            "invoice_date": values["invoice_date"], "due_date": values["due_date"], "status": values["status"],
            "subtotal": totals["subtotal"], "discount_value": values["discount_value"],
            "discount_type": _disc(values["discount_kind"], "invoice"),
            "tax_rate_name": tax_name, "tax_rate_percent": tax_percent, "tax_amount": totals["tax_amount"],
            "tax_manual_override": values["manual_override"], "tax_manual_rate": values["manual_rate"],
            "tax_manual_amount": values["manual_amount"], "tax_manual_reason": values.get("manual_reason") or None,
            "shipping_amount": values["shipping"], "total": totals["total"], "deposit_amount": values["deposit"],
            "deposit_payment_method": values.get("deposit_payment_method") or None,
            "deposit_reference_no": values.get("deposit_reference_no") or None,
            "deposit_to_account_id": values.get("deposit_to_account_id"),
            "deposit_to_account_name": values.get("deposit_to_account_name") or None,
            "balance_due": totals["balance_due"],
            "payment_instructions": values.get("payment_instructions") or None,
            "note_to_customer": values.get("note_to_customer") or None,
            "internal_notes": values.get("internal_notes") or None,
            "memo_on_statement": values.get("memo_on_statement") or None,
            "lines": [{
                "line_number": i + 1, "line_type": line.get("line_type", "item"), "item_id": line.get("item_id"),
                "item_name": line.get("item_name"), "sku": line.get("sku"), "service_date": line.get("service_date"),
                "description": line.get("description"), "quantity": line["quantity"], "unit_price": line["unit_price"],
                "amount": line["amount"], "text": line.get("text"), "tax": bool(line.get("taxable")),
            } for i, line in enumerate(lines)],
            "attachments": values.get("attachments", []),
        }

    @mcp.tool(annotations=additive("Create invoice"))
    async def create_invoice(
        customer_id: Annotated[int, Field(description="Customer id.")],
        lines: Annotated[list[SalesLine], Field(description="Product / service lines (at least one).")],
        invoice_date: Annotated[str | None, Field(description="Invoice date YYYY-MM-DD; default the workspace date.")] = None,
        terms: Annotated[str | None, Field(description="A term name (list_payment_terms); default the customer's terms, else Net 30.")] = None,
        due_date: Annotated[str | None, Field(description="Due date YYYY-MM-DD; default from the terms.")] = None,
        invoice_number: Annotated[str | None, Field(description="Invoice no.; default the next number.")] = None,
        discount_value: Annotated[float, Field(description="Discount (percent or amount, see discount_type).")] = 0,
        discount_type: Annotated[DiscountType, Field(description="percent or amount.")] = "percent",
        tax_rate_name: Annotated[str | None, Field(description="A sales tax rate offered by the form (list_tax_rates); default "
                                                               "the customer's default tax code when it is offered.")] = None,
        manual_tax_amount: Annotated[float | None, Field(description="Override the sales tax with this amount (the Sales tax "
                                                                     "drawer's manual override).")] = None,
        manual_tax_rate: Annotated[float | None, Field(description="Or override with this percent rate.")] = None,
        manual_tax_reason: str | None = None,
        shipping_amount: float = 0,
        deposit_amount: Annotated[float, Field(description="Deposit received with the invoice (reduces the balance due).")] = 0,
        deposit_payment_method: str | None = None,
        ship_to: Annotated[str | None, Field(description="Ship-to address; default the customer's shipping (or billing) address.")] = None,
        customer_email: Annotated[str | None, Field(description="Default the customer's email.")] = None,
        note_to_customer: str | None = None,
        memo_on_statement: str | None = None,
        internal_notes: str | None = None,
        payment_instructions: str | None = None,
        source_transaction_ids: Annotated[list[int] | None, Field(description="Estimates / delayed charges / delayed credits "
                                                                              "this invoice is made from; they are marked Converted.")] = None,
    ) -> dict[str, Any]:
        """Create an invoice with the invoice form's Save. The form's arithmetic is applied: line amount = quantity x
        rate, subtotal, discount, tax on the taxable lines (after discount), shipping, total, balance due = total -
        deposit. The app numbers it, sets it 'Opened', posts it to Accounts Receivable and applies any open credits
        of the customer."""
        customer = await customer_or_error(customer_id)
        resolved = await _sales.resolve_lines(lines)
        today = await store.today_iso()
        date_ = store.iso_date(invoice_date, "invoice_date") or today
        names = await _sales.term_names()
        chosen_terms = terms if terms is not None else (customer.get("payment_terms") if customer.get("payment_terms") in names else "Net 30")
        if chosen_terms and chosen_terms not in names:
            raise ToolError(f"Argument 'terms' must be one of: {', '.join(names)} (got {terms!r}).")
        due = store.iso_date(due_date, "due_date") or _sales.due_from_terms(chosen_terms, date_, store.add_days(date_, 30))
        tax = await _sales.tax_rate(tax_rate_name) if tax_rate_name else await _sales.customer_tax_default(customer)
        sources = list(source_transaction_ids or [])
        for txn_id in sources:
            src = await sales_txn(txn_id, "source_transaction_ids")
            if src.get("txn_type") not in ("Estimate", "Delayed Charge", "Delayed Credit", "Charge", "Credit"):
                raise ToolError(f"Transaction {txn_id} is a {src.get('txn_type')}; only estimates and delayed charges / "
                                "credits can be converted into an invoice (argument 'source_transaction_ids').")
        shipping_default = customer.get("shipping_address") if customer.get("shipping_same_as_billing") is False and customer.get("shipping_address") else customer.get("billing_address")
        payload = await invoice_payload(customer, resolved, {
            "invoice_date": date_, "due_date": due, "terms": chosen_terms, "invoice_number": invoice_number,
            "status": "Opened", "discount_value": float(discount_value), "discount_kind": discount_type, "tax": tax,
            "manual_override": manual_tax_amount is not None or manual_tax_rate is not None,
            "manual_rate": float(manual_tax_rate or 0), "manual_amount": float(manual_tax_amount or 0),
            "manual_reason": manual_tax_reason, "shipping": float(shipping_amount), "deposit": float(deposit_amount),
            "deposit_payment_method": deposit_payment_method, "deposit_to_account_name": "Undeposited Funds",
            "ship_to": ship_to if ship_to is not None else (shipping_default or ""),
            **({"customer_email": customer_email} if customer_email is not None else {}),
            "note_to_customer": note_to_customer, "memo_on_statement": memo_on_statement,
            "internal_notes": internal_notes, "payment_instructions": payment_instructions,
        })
        if sources:
            payload["source_txn_ids"] = sources
        created = await client.post("/invoices", payload)
        created = created or {}
        return result("created", "Invoice", created, transaction_id=created.get("transaction_id"),
                      invoice_id=created.get("id"), invoice_number=created.get("invoice_number"))

    @mcp.tool(annotations=destructive("Update invoice"))
    async def update_invoice(
        transaction_id: Annotated[int, Field(description="The invoice's transaction id.")],
        lines: Annotated[list[SalesLine] | None, Field(description="New product / service lines; replaces every line.")] = None,
        invoice_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        terms: Annotated[str | None, Field(description="A term name; also moves the due date unless due_date is given.")] = None,
        due_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        invoice_number: str | None = None,
        discount_value: float | None = None,
        discount_type: DiscountType | None = None,
        tax_rate_name: Annotated[str | None, Field(description="A rate from list_tax_rates; '' removes the tax rate.")] = None,
        shipping_amount: float | None = None,
        deposit_amount: float | None = None,
        ship_to: str | None = None,
        customer_email: str | None = None,
        note_to_customer: str | None = None,
        memo_on_statement: str | None = None,
        internal_notes: str | None = None,
        payment_instructions: str | None = None,
    ) -> dict[str, Any]:
        """Edit an invoice and save it as the invoice form does: the stored invoice is reloaded, the changes applied
        and the whole form saved again with its totals recomputed. Its status is kept, and the app keeps the payments
        and credits already applied (it refuses a total below them)."""
        inv = await _doc("/invoices/by-transaction/{txn_id}", "Invoice", transaction_id, ("Invoice",))
        changes = compact({"lines": lines, "invoice_date": invoice_date, "terms": terms, "due_date": due_date,
                           "invoice_number": invoice_number, "discount_value": discount_value, "discount_type": discount_type,
                           "tax_rate_name": tax_rate_name, "shipping_amount": shipping_amount, "deposit_amount": deposit_amount,
                           "ship_to": ship_to, "customer_email": customer_email, "note_to_customer": note_to_customer,
                           "memo_on_statement": memo_on_statement, "internal_notes": internal_notes,
                           "payment_instructions": payment_instructions})
        nothing_to_change(changes, "update_invoice")
        if str(inv.get("status") or "").lower() == "voided":
            raise ToolError("This invoice is voided; a voided invoice cannot be edited.")
        customer = await customer_or_error(inv["customer_id"]) if inv.get("customer_id") else {"id": None}
        new_lines = await _sales.resolve_lines(lines) if lines is not None else _stored_lines(inv)
        date_ = store.iso_date(invoice_date, "invoice_date") or inv.get("invoice_date")
        chosen_terms = terms if terms is not None else inv.get("terms")
        if terms:
            names = await _sales.term_names()
            if terms not in names:
                raise ToolError(f"Argument 'terms' must be one of: {', '.join(names)} (got {terms!r}).")
        due = store.iso_date(due_date, "due_date") or (
            _sales.due_from_terms(chosen_terms, date_, inv.get("due_date")) if (terms or invoice_date) else inv.get("due_date"))
        if tax_rate_name is not None:
            tax = await _sales.tax_rate(tax_rate_name) if tax_rate_name else (None, 0.0)
        else:
            tax = (inv.get("tax_rate_name"), float(inv.get("tax_rate_percent") or 0))
        payload = await invoice_payload(customer, new_lines, {
            "invoice_date": date_, "due_date": due, "terms": chosen_terms,
            "invoice_number": invoice_number if invoice_number is not None else inv.get("invoice_number"),
            "status": inv.get("status") or "Opened",
            "discount_value": float(discount_value if discount_value is not None else inv.get("discount_value") or 0),
            "discount_kind": discount_type or _disc_back(inv.get("discount_type")), "tax": tax,
            "manual_override": bool(inv.get("tax_manual_override")), "manual_rate": float(inv.get("tax_manual_rate") or 0),
            "manual_amount": float(inv.get("tax_manual_amount") or 0), "manual_reason": inv.get("tax_manual_reason"),
            "shipping": float(shipping_amount if shipping_amount is not None else inv.get("shipping_amount") or 0),
            "deposit": float(deposit_amount if deposit_amount is not None else inv.get("deposit_amount") or 0),
            "deposit_payment_method": inv.get("deposit_payment_method"), "deposit_reference_no": inv.get("deposit_reference_no"),
            "deposit_to_account_id": inv.get("deposit_to_account_id"), "deposit_to_account_name": inv.get("deposit_to_account_name"),
            "customer_email": customer_email if customer_email is not None else inv.get("customer_email"),
            "bill_to": inv.get("bill_to"), "ship_to": ship_to if ship_to is not None else inv.get("ship_to"),
            "ship_via": inv.get("ship_via"), "shipping_date": inv.get("shipping_date"), "tracking_no": inv.get("tracking_no"),
            "note_to_customer": note_to_customer if note_to_customer is not None else inv.get("note_to_customer"),
            "memo_on_statement": memo_on_statement if memo_on_statement is not None else inv.get("memo_on_statement"),
            "internal_notes": internal_notes if internal_notes is not None else inv.get("internal_notes"),
            "payment_instructions": payment_instructions if payment_instructions is not None else inv.get("payment_instructions"),
            "attachments": [{"name": a.get("name"), "url": a.get("url"), "size": a.get("size") or 0,
                             "attach_to_email": a.get("attach_to_email", True)} for a in inv.get("attachments") or []],
        })
        if customer.get("id") is None:
            payload["customer_id"], payload["customer_name"] = inv.get("customer_id"), inv.get("customer_name")
        updated = await client.patch(f"/invoices/{inv['id']}", payload)
        return result("updated", "Invoice", updated, transaction_id=transaction_id, invoice_id=inv["id"])

    # ── estimates ────────────────────────────────────────────────────────
    def estimate_payload(customer: dict[str, Any], lines: list[dict[str, Any]], v: dict[str, Any]) -> dict[str, Any]:
        tax_name, tax_percent = v["tax"]
        totals = _sales.estimate_totals(lines, discount_value=v["discount_value"], discount_type=v["discount_kind"],
                                        tax_percent=tax_percent, manual_override=v["manual_override"],
                                        manual_rate=v["manual_rate"], manual_amount=v["manual_amount"], shipping=v["shipping"])
        return compact({
            "customer_id": customer.get("id"), "customer_name": customer.get("display_name"),
            "customer_email": v.get("customer_email", customer.get("email")), "bill_to": v.get("bill_to", customer.get("billing_address")),
            "ship_to": v.get("ship_to"), "estimate_number": v.get("estimate_number"), "terms": v.get("terms") or None,
            "estimate_date": v["estimate_date"], "expiration_date": v["expiration_date"], "status": v["status"],
            "subtotal": totals["subtotal"], "discount_value": v["discount_value"],
            "discount_type": _disc(v["discount_kind"], "estimate"), "discount_after_tax": False,
            "tax_rate_name": tax_name or None, "tax_rate_percent": tax_percent, "tax_amount": totals["tax_amount"],
            "tax_manual_override": v["manual_override"], "tax_manual_rate": v["manual_rate"],
            "tax_manual_amount": v["manual_amount"], "shipping_amount": v["shipping"], "total": totals["total"],
            "note_to_customer": v.get("note_to_customer") or None, "internal_notes": v.get("internal_notes") or None,
            "memo_on_statement": v.get("memo_on_statement") or None,
            "payment_instructions": v.get("payment_instructions") or None,
            "accepted_by": v.get("accepted_by") or None, "accepted_date": v.get("accepted_date") or None,
            "lines": [compact({
                "line_number": i + 1, "line_type": line.get("line_type", "item"), "item_id": line.get("item_id"),
                "item_name": line.get("item_name"), "sku": line.get("sku"), "description": line.get("description"),
                "quantity": line["quantity"], "unit_price": line["unit_price"], "amount": line["amount"],
                "text": line.get("text"), "service_date": line.get("service_date"),
            }) for i, line in enumerate(lines)],
        })

    def us_or_none(iso: str | None) -> str | None:
        return store.us_date(iso) if iso else None

    @mcp.tool(annotations=additive("Create estimate"))
    async def create_estimate(
        customer_id: Annotated[int, Field(description="Customer id.")],
        lines: Annotated[list[SalesLine], Field(description="Product / service lines (at least one).")],
        estimate_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        expiration_date: Annotated[str | None, Field(description="YYYY-MM-DD; default 30 days after the estimate date.")] = None,
        status: Annotated[str, Field(description="Pending (default), Accepted, Converted, Declined or Closed.")] = "Pending",
        accepted_by: Annotated[str | None, Field(description="Name of the person at the customer who accepted it (Accepted only).")] = None,
        accepted_date: Annotated[str | None, Field(description="Date it was accepted, YYYY-MM-DD.")] = None,
        terms: str | None = None,
        estimate_number: Annotated[str | None, Field(description="Estimate no.; default the next number (from 1001).")] = None,
        discount_value: float = 0,
        discount_type: DiscountType = "percent",
        tax_rate_name: Annotated[str | None, Field(description="A rate from list_tax_rates.")] = None,
        shipping_amount: float = 0,
        note_to_customer: str | None = None,
        memo_on_statement: str | None = None,
        internal_notes: str | None = None,
    ) -> dict[str, Any]:
        """Create an estimate (quote) with the estimate form's Save. Line amounts, discount, tax and total are worked out
        as the form does; the form stores the estimate and expiration dates as MM/DD/YYYY text."""
        customer = await customer_or_error(customer_id)
        resolved = await _sales.resolve_lines(lines)
        date_ = store.iso_date(estimate_date, "estimate_date") or await store.today_iso()
        expires = store.iso_date(expiration_date, "expiration_date") or store.add_days(date_, 30)
        tax = await _sales.tax_rate(tax_rate_name) if tax_rate_name else await _sales.customer_tax_default(customer)
        payload = estimate_payload(customer, resolved, {
            "estimate_date": store.us_date(date_), "expiration_date": store.us_date(expires),
            "status": one_of(status, ESTIMATE_STATUSES, "status"), "terms": terms, "estimate_number": estimate_number,
            "discount_value": float(discount_value), "discount_kind": discount_type, "tax": tax,
            "manual_override": False, "manual_rate": 0.0, "manual_amount": 0.0, "shipping": float(shipping_amount),
            "note_to_customer": note_to_customer, "memo_on_statement": memo_on_statement, "internal_notes": internal_notes,
            "accepted_by": accepted_by, "accepted_date": us_or_none(store.iso_date(accepted_date, "accepted_date")),
        })
        created = await client.post("/estimates", payload) or {}
        return result("created", "Estimate", created, transaction_id=created.get("transaction_id"),
                      estimate_id=created.get("id"), estimate_number=created.get("estimate_number"))

    @mcp.tool(annotations=destructive("Update estimate"))
    async def update_estimate(
        transaction_id: Annotated[int, Field(description="The estimate's transaction id.")],
        status: Annotated[str | None, Field(description="Pending, Accepted, Converted, Declined or Closed.")] = None,
        lines: Annotated[list[SalesLine] | None, Field(description="New lines; replaces every line.")] = None,
        estimate_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        expiration_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        accepted_by: str | None = None,
        accepted_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        terms: str | None = None,
        discount_value: float | None = None,
        discount_type: DiscountType | None = None,
        tax_rate_name: str | None = None,
        shipping_amount: float | None = None,
        note_to_customer: str | None = None,
        memo_on_statement: str | None = None,
        internal_notes: str | None = None,
    ) -> dict[str, Any]:
        """Edit an estimate (status, lines, dates, ...) and save it as the estimate form does: reloaded, changed and
        saved whole with its totals recomputed."""
        est = await _doc("/estimates/by-transaction/{txn_id}", "Estimate", transaction_id, ("Estimate",))
        changes = compact({"status": status, "lines": lines, "estimate_date": estimate_date, "expiration_date": expiration_date,
                           "accepted_by": accepted_by, "accepted_date": accepted_date, "terms": terms,
                           "discount_value": discount_value, "discount_type": discount_type, "tax_rate_name": tax_rate_name,
                           "shipping_amount": shipping_amount, "note_to_customer": note_to_customer,
                           "memo_on_statement": memo_on_statement, "internal_notes": internal_notes})
        nothing_to_change(changes, "update_estimate")
        customer = await customer_or_error(est["customer_id"]) if est.get("customer_id") else {}
        new_lines = await _sales.resolve_lines(lines) if lines is not None else _stored_lines(est)
        if tax_rate_name is not None:
            tax = await _sales.tax_rate(tax_rate_name) if tax_rate_name else (None, 0.0)
        else:
            tax = (est.get("tax_rate_name"), float(est.get("tax_rate_percent") or 0))
        payload = estimate_payload(customer, new_lines, {
            "estimate_date": us_or_none(store.iso_date(estimate_date, "estimate_date")) or est.get("estimate_date"),
            "expiration_date": us_or_none(store.iso_date(expiration_date, "expiration_date")) or est.get("expiration_date"),
            "status": one_of(status, ESTIMATE_STATUSES, "status") or est.get("status") or "Pending",
            "terms": terms if terms is not None else est.get("terms"), "estimate_number": est.get("estimate_number"),
            "discount_value": float(discount_value if discount_value is not None else est.get("discount_value") or 0),
            "discount_kind": discount_type or _disc_back(est.get("discount_type")), "tax": tax,
            "manual_override": bool(est.get("tax_manual_override")), "manual_rate": float(est.get("tax_manual_rate") or 0),
            "manual_amount": float(est.get("tax_manual_amount") or 0),
            "shipping": float(shipping_amount if shipping_amount is not None else est.get("shipping_amount") or 0),
            "customer_email": est.get("customer_email"), "bill_to": est.get("bill_to"), "ship_to": est.get("ship_to"),
            "note_to_customer": note_to_customer if note_to_customer is not None else est.get("note_to_customer"),
            "memo_on_statement": memo_on_statement if memo_on_statement is not None else est.get("memo_on_statement"),
            "internal_notes": internal_notes if internal_notes is not None else est.get("internal_notes"),
            "payment_instructions": est.get("payment_instructions"),
            "accepted_by": accepted_by if accepted_by is not None else est.get("accepted_by"),
            "accepted_date": us_or_none(store.iso_date(accepted_date, "accepted_date")) if accepted_date is not None else est.get("accepted_date"),
        })
        if not customer:
            payload["customer_id"], payload["customer_name"] = est.get("customer_id"), est.get("customer_name")
        updated = await client.patch(f"/estimates/{est['id']}", payload)
        return result("updated", "Estimate", updated, transaction_id=transaction_id, estimate_id=est["id"])

    @mcp.tool(annotations=destructive("Delete estimate"))
    async def delete_estimate(transaction_id: Annotated[int, Field(description="The estimate's transaction id.")]) -> dict[str, Any]:
        """Delete an estimate (the Estimates list's Delete): the estimate, its lines and its transaction are removed."""
        est = await _doc("/estimates/by-transaction/{txn_id}", "Estimate", transaction_id, ("Estimate",))
        await client.delete(f"/estimates/{est['id']}")
        return result("deleted", "Estimate", {"transaction_id": transaction_id, "estimate_id": est["id"],
                                              "estimate_number": est.get("estimate_number")})

    # ── credit memos, refund receipts, sales receipts ────────────────────
    def credit_lines(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"line_number": i + 1, "line_type": "item", "item_id": line.get("item_id"), "item_name": line.get("item_name"),
                 "description": line.get("description"), "quantity": line["quantity"], "unit_price": line["unit_price"],
                 "amount": line["amount"], "tax": bool(line.get("taxable"))}
                for i, line in enumerate(lines) if line.get("item_id") or line.get("description")]

    @mcp.tool(annotations=additive("Create credit memo"))
    async def create_credit_memo(
        customer_id: Annotated[int, Field(description="Customer id.")],
        lines: Annotated[list[SalesLine], Field(description="Product / service lines being credited (at least one).")],
        credit_memo_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        discount_value: float = 0,
        discount_type: DiscountType = "percent",
        tax_rate_name: Annotated[str | None, Field(description="A rate from list_tax_rates.")] = None,
        shipping_amount: float = 0,
        note_to_customer: Annotated[str | None, Field(description=f"Default '{NOTE_DEFAULT}'.")] = None,
        memo_on_statement: str | None = None,
    ) -> dict[str, Any]:
        """Issue a credit memo with the credit memo form's Save. The app numbers it and applies the credit to the
        customer's open invoices (oldest first); what is left stays as an unapplied credit."""
        customer = await customer_or_error(customer_id)
        resolved = await _sales.resolve_lines(lines)
        tax_name, tax_percent = await _sales.tax_rate(tax_rate_name) if tax_rate_name else await _sales.customer_tax_default(customer)
        totals = _sales.credit_totals(resolved, discount_value=float(discount_value), discount_type=discount_type,
                                      tax_percent=tax_percent, manual_tax=None, shipping=float(shipping_amount))
        payload = {
            "customer_id": customer_id, "customer_name": customer.get("display_name"),
            "customer_email": customer.get("email") or None, "bill_to": customer.get("billing_address") or None,
            "credit_memo_date": store.iso_date(credit_memo_date, "credit_memo_date") or await store.today_iso(),
            "status": "Applied", "subtotal": totals["subtotal"], "discount_value": float(discount_value),
            "discount_type": _disc(discount_type, "credit_memo"), "tax_rate_name": tax_name, "tax_rate_percent": tax_percent,
            "tax_amount": totals["tax_amount"], "shipping_amount": float(shipping_amount), "total": totals["total"],
            "balance_due": 0, "location_of_sale": None,
            "note_to_customer": note_to_customer if note_to_customer is not None else NOTE_DEFAULT,
            "memo_on_statement": memo_on_statement or None, "lines": credit_lines(resolved),
        }
        created = await client.post("/credit-memos", payload) or {}
        return result("created", "Credit memo", created, transaction_id=created.get("transaction_id"),
                      credit_memo_id=created.get("id"), credit_memo_number=created.get("credit_memo_number"))

    def refund_payload(customer: dict[str, Any], lines: list[dict[str, Any]], v: dict[str, Any]) -> dict[str, Any]:
        tax_name, tax_percent = v["tax"]
        totals = _sales.credit_totals(lines, discount_value=v["discount_value"], discount_type=v["discount_kind"],
                                      tax_percent=tax_percent, manual_tax=v.get("manual_tax"), shipping=0.0)
        return {
            "customer_id": customer.get("id"), "customer_name": customer.get("display_name"),
            "customer_email": v.get("customer_email") or None, "bill_to": v.get("bill_to") or None,
            "refund_receipt_date": v["date"], "status": v["status"], "subtotal": totals["subtotal"],
            "discount_value": v["discount_value"], "discount_type": _disc(v["discount_kind"], "refund"),
            "discount_after_tax": False, "tax_rate_name": tax_name or None, "tax_rate_percent": tax_percent,
            "tax_amount": totals["tax_amount"], "tax_amount_manual": v.get("manual_tax"), "total": totals["total"],
            "balance_due": v["balance_due"], "note_to_customer": v.get("note_to_customer") or None,
            "memo_on_statement": v.get("memo_on_statement") or None, "payment_method_id": v.get("payment_method_id"),
            "payment_method_name": v.get("payment_method_name") or None,
            "refund_from_account_id": v.get("refund_from_account_id"),
            "refund_from_account_name": v.get("refund_from_account_name") or None,
            "check_no": v.get("check_no") or None, "print_later": bool(v.get("print_later")),
            "location_of_sale": v.get("location_of_sale") or None, "lines": credit_lines(lines),
        }

    @mcp.tool(annotations=additive("Create refund receipt"))
    async def create_refund_receipt(
        customer_id: Annotated[int, Field(description="Customer id.")],
        lines: Annotated[list[SalesLine], Field(description="Product / service lines refunded (at least one).")],
        refund_from_account_id: Annotated[int, Field(description="Account the refund is paid from (required by the form; list_accounts).")],
        payment_method_id: Annotated[int | None, Field(description="Payment method (list_payment_methods), e.g. Cash or Check.")] = None,
        refund_receipt_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        check_no: str | None = None,
        print_later: bool = False,
        discount_value: float = 0,
        discount_type: DiscountType = "percent",
        tax_rate_name: Annotated[str | None, Field(description="A rate from list_tax_rates.")] = None,
        note_to_customer: Annotated[str | None, Field(description=f"Default '{NOTE_DEFAULT}'.")] = None,
        memo_on_statement: str | None = None,
    ) -> dict[str, Any]:
        """Record a refund receipt (money paid back to a customer) with the refund receipt form's Save; it is saved
        with status 'Paid'."""
        customer = await customer_or_error(customer_id)
        resolved = await _sales.resolve_lines(lines)
        tax = await _sales.tax_rate(tax_rate_name) if tax_rate_name else await _sales.customer_tax_default(customer)
        payload = refund_payload(customer, resolved, {
            "date": store.iso_date(refund_receipt_date, "refund_receipt_date") or await store.today_iso(),
            "status": "Paid", "balance_due": 0, "discount_value": float(discount_value), "discount_kind": discount_type,
            "tax": tax, "customer_email": customer.get("email"), "bill_to": customer.get("billing_address"),
            "note_to_customer": note_to_customer if note_to_customer is not None else NOTE_DEFAULT,
            "memo_on_statement": memo_on_statement, "payment_method_id": payment_method_id,
            "payment_method_name": await _sales.payment_method_name(payment_method_id),
            "refund_from_account_id": refund_from_account_id,
            "refund_from_account_name": await _sales.account_name(refund_from_account_id, "refund_from_account_id"),
            "check_no": check_no, "print_later": print_later,
        })
        created = await client.post("/refund-receipts", payload) or {}
        return result("created", "Refund receipt", created, transaction_id=created.get("transaction_id"),
                      refund_receipt_id=created.get("id"), refund_receipt_number=created.get("refund_receipt_number"))

    @mcp.tool(annotations=destructive("Update refund receipt"))
    async def update_refund_receipt(
        transaction_id: Annotated[int, Field(description="The refund receipt's transaction id.")],
        payment_method_id: int | None = None,
        refund_from_account_id: int | None = None,
        lines: Annotated[list[SalesLine] | None, Field(description="New lines; replaces every line.")] = None,
        refund_receipt_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        check_no: str | None = None,
        print_later: bool | None = None,
        discount_value: float | None = None,
        discount_type: DiscountType | None = None,
        tax_rate_name: str | None = None,
        note_to_customer: str | None = None,
        memo_on_statement: str | None = None,
    ) -> dict[str, Any]:
        """Edit a refund receipt and save it as its form does (reloaded, changed, saved whole with totals recomputed;
        the status and balance are kept)."""
        rr = await _doc("/refund-receipts/by-transaction/{txn_id}", "Refund receipt", transaction_id, ("Refund", "Refund Receipt"))
        changes = compact({"payment_method_id": payment_method_id, "refund_from_account_id": refund_from_account_id,
                           "lines": lines, "refund_receipt_date": refund_receipt_date, "check_no": check_no,
                           "print_later": print_later, "discount_value": discount_value, "discount_type": discount_type,
                           "tax_rate_name": tax_rate_name, "note_to_customer": note_to_customer,
                           "memo_on_statement": memo_on_statement})
        nothing_to_change(changes, "update_refund_receipt")
        customer = await customer_or_error(rr["customer_id"]) if rr.get("customer_id") else {"id": rr.get("customer_id"), "display_name": rr.get("customer_name")}
        new_lines = await _sales.resolve_lines(lines) if lines is not None else _stored_lines(rr)
        if tax_rate_name is not None:
            tax = await _sales.tax_rate(tax_rate_name) if tax_rate_name else (None, 0.0)
        else:
            tax = (rr.get("tax_rate_name"), float(rr.get("tax_rate_percent") or 0))
        method_id = payment_method_id if payment_method_id is not None else rr.get("payment_method_id")
        account_id = refund_from_account_id if refund_from_account_id is not None else rr.get("refund_from_account_id")
        payload = refund_payload(customer, new_lines, {
            "date": store.iso_date(refund_receipt_date, "refund_receipt_date") or rr.get("refund_receipt_date"),
            "status": rr.get("status") or "Paid", "balance_due": float(rr.get("balance_due") or 0),
            "discount_value": float(discount_value if discount_value is not None else rr.get("discount_value") or 0),
            "discount_kind": discount_type or _disc_back(rr.get("discount_type")), "tax": tax,
            "manual_tax": rr.get("tax_amount_manual"), "customer_email": rr.get("customer_email"), "bill_to": rr.get("bill_to"),
            "note_to_customer": note_to_customer if note_to_customer is not None else rr.get("note_to_customer"),
            "memo_on_statement": memo_on_statement if memo_on_statement is not None else rr.get("memo_on_statement"),
            "payment_method_id": method_id,
            "payment_method_name": (await _sales.payment_method_name(method_id)) if payment_method_id is not None else rr.get("payment_method_name"),
            "refund_from_account_id": account_id,
            "refund_from_account_name": (await _sales.account_name(account_id, "refund_from_account_id")) if refund_from_account_id is not None else rr.get("refund_from_account_name"),
            "check_no": check_no if check_no is not None else rr.get("check_no"),
            "print_later": print_later if print_later is not None else rr.get("print_later"),
            "location_of_sale": rr.get("location_of_sale"),
        })
        updated = await client.patch(f"/refund-receipts/{rr['id']}", payload)
        return result("updated", "Refund receipt", updated, transaction_id=transaction_id, refund_receipt_id=rr["id"])

    def receipt_payload(customer: dict[str, Any], lines: list[dict[str, Any]], v: dict[str, Any]) -> dict[str, Any]:
        rate_name = v.get("tax_rate_name")
        if rate_name and rate_name not in _sales.SALES_RECEIPT_TAX_RATES:
            raise ToolError("Argument 'tax_rate_name' must be one the sales receipt form offers: "
                            f"{', '.join(_sales.SALES_RECEIPT_TAX_RATES)} (got {rate_name!r}).")
        percent = _sales.SALES_RECEIPT_TAX_RATES.get(rate_name or "", 0.0)
        totals = _sales.sales_receipt_totals(lines, discount_value=v["discount_value"], discount_type=v["discount_kind"],
                                             tax_percent=percent)
        return {
            "customer_id": customer.get("id"), "customer_name": customer.get("display_name") or None,
            "customer_email": v.get("customer_email") or None, "send_later": bool(v.get("send_later")),
            "bill_to": v.get("bill_to") or None, "receipt_date": v["date"], "location_of_sale": v.get("location_of_sale") or None,
            "status": "Paid", "payment_method_id": v.get("payment_method_id"),
            "deposit_to_account_id": v.get("deposit_to_account_id"), "reference_no": v.get("reference_no") or None,
            "subtotal": totals["subtotal"], "discount_value": v["discount_value"],
            "discount_type": _disc(v["discount_kind"], "sales_receipt"), "discount_after_tax": False,
            "tax_rate_name": rate_name or None, "tax_rate_percent": percent, "tax_amount": totals["tax_amount"],
            "total": totals["total"], "amount_received": totals["total"], "balance_due": 0,
            "message_on_receipt": v.get("message_on_receipt") or None,
            "message_on_statement": v.get("message_on_statement") or None,
            "lines": [{"line_number": i + 1, "item_id": line.get("item_id"), "item_name": line.get("item_name"),
                       "description": line.get("description"), "quantity": line["quantity"],
                       "unit_price": line["unit_price"], "amount": line["amount"], "tax": bool(line.get("taxable"))}
                      for i, line in enumerate(lines) if line.get("item_id") or line.get("description")],
        }

    @mcp.tool(annotations=additive("Create sales receipt"))
    async def create_sales_receipt(
        customer_id: Annotated[int, Field(description="Customer id.")],
        lines: Annotated[list[SalesLine], Field(description="Product / service lines sold (at least one).")],
        payment_method_id: Annotated[int | None, Field(description="Payment method (list_payment_methods).")] = None,
        deposit_to_account_id: Annotated[int | None, Field(description="Account the money is deposited to (list_accounts); "
                                                                       "default 'Undeposited Funds' when the chart of accounts "
                                                                       "has it, as the form preselects.")] = None,
        receipt_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        reference_no: str | None = None,
        discount_value: float = 0,
        discount_type: DiscountType = "percent",
        tax_rate_name: Annotated[str | None, Field(description="California (8%) or Tucson (9.10%) (the rates this form offers).")] = None,
        message_on_receipt: Annotated[str | None, Field(description=f"Default '{NOTE_DEFAULT}'.")] = None,
        message_on_statement: str | None = None,
        send_later: bool = False,
    ) -> dict[str, Any]:
        """Record a sales receipt (a sale paid on the spot) with the sales receipt form's Save. It is saved 'Paid' with
        the amount received equal to the total; the form stores the receipt date as MM/DD/YYYY text."""
        customer = await customer_or_error(customer_id)
        resolved = await _sales.resolve_lines(lines)
        await _sales.payment_method_name(payment_method_id)
        await _sales.account_name(deposit_to_account_id, "deposit_to_account_id")
        if deposit_to_account_id is None:
            deposit_to_account_id = await _sales.undeposited_funds_id()
        date_ = store.iso_date(receipt_date, "receipt_date") or await store.today_iso()
        payload = receipt_payload(customer, resolved, {
            "date": store.us_date(date_), "payment_method_id": payment_method_id,
            "deposit_to_account_id": deposit_to_account_id, "reference_no": reference_no,
            "discount_value": float(discount_value), "discount_kind": discount_type, "tax_rate_name": tax_rate_name,
            "customer_email": customer.get("email"), "bill_to": customer.get("billing_address"), "send_later": send_later,
            "message_on_receipt": message_on_receipt if message_on_receipt is not None else NOTE_DEFAULT,
            "message_on_statement": message_on_statement,
        })
        created = await client.post("/sales-receipts", payload) or {}
        return result("created", "Sales receipt", created, transaction_id=created.get("transaction_id"),
                      sales_receipt_id=created.get("id"), receipt_number=created.get("receipt_number"))

    @mcp.tool(annotations=destructive("Update sales receipt"))
    async def update_sales_receipt(
        transaction_id: Annotated[int, Field(description="The sales receipt's transaction id.")],
        payment_method_id: int | None = None,
        deposit_to_account_id: int | None = None,
        lines: Annotated[list[SalesLine] | None, Field(description="New lines; replaces every line.")] = None,
        receipt_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        reference_no: str | None = None,
        discount_value: float | None = None,
        discount_type: DiscountType | None = None,
        tax_rate_name: str | None = None,
        message_on_receipt: str | None = None,
        message_on_statement: str | None = None,
        send_later: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a sales receipt and save it as its form does (reloaded, changed, saved whole with totals recomputed)."""
        sr = await _doc("/sales-receipts/by-transaction/{txn_id}", "Sales receipt", transaction_id, ("Sales Receipt",))
        changes = compact({"payment_method_id": payment_method_id, "deposit_to_account_id": deposit_to_account_id,
                           "lines": lines, "receipt_date": receipt_date, "reference_no": reference_no,
                           "discount_value": discount_value, "discount_type": discount_type, "tax_rate_name": tax_rate_name,
                           "message_on_receipt": message_on_receipt, "message_on_statement": message_on_statement,
                           "send_later": send_later})
        nothing_to_change(changes, "update_sales_receipt")
        await _sales.payment_method_name(payment_method_id)
        await _sales.account_name(deposit_to_account_id, "deposit_to_account_id")
        customer = {"id": sr.get("customer_id"), "display_name": sr.get("customer_name")}
        new_lines = await _sales.resolve_lines(lines) if lines is not None else _stored_lines(sr)
        stored_kind = "percent" if (sr.get("discount_type") or "percent") == "percent" else "amount"
        payload = receipt_payload(customer, new_lines, {
            "date": store.us_date(store.iso_date(receipt_date, "receipt_date")) if receipt_date else sr.get("receipt_date"),
            "payment_method_id": payment_method_id if payment_method_id is not None else sr.get("payment_method_id"),
            "deposit_to_account_id": deposit_to_account_id if deposit_to_account_id is not None else sr.get("deposit_to_account_id"),
            "reference_no": reference_no if reference_no is not None else sr.get("reference_no"),
            "discount_value": float(discount_value if discount_value is not None else sr.get("discount_value") or 0),
            "discount_kind": discount_type or stored_kind,
            "tax_rate_name": tax_rate_name if tax_rate_name is not None else sr.get("tax_rate_name"),
            "customer_email": sr.get("customer_email"), "bill_to": sr.get("bill_to"),
            "send_later": send_later if send_later is not None else sr.get("send_later"),
            "location_of_sale": sr.get("location_of_sale"),
            "message_on_receipt": message_on_receipt if message_on_receipt is not None else sr.get("message_on_receipt"),
            "message_on_statement": message_on_statement if message_on_statement is not None else sr.get("message_on_statement"),
        })
        updated = await client.patch(f"/sales-receipts/{sr['id']}", payload)
        return result("updated", "Sales receipt", updated, transaction_id=transaction_id, sales_receipt_id=sr["id"])

    # ── row actions of the Sales transactions list ───────────────────────
    @mcp.tool(annotations=destructive("Update sales transaction status"))
    async def update_sales_transaction_status(
        transaction_id: Annotated[int, Field(description="Transaction id (from list_sales_transactions).")],
        status: Annotated[str | None, Field(description="Open, Overdue, Paid, Pending, Accepted, Closed, Converted, Declined, "
                                                        "Expired or Voided (the statuses of the list's status filter).")] = None,
        delivery_method: Annotated[str | None, Field(description="Print later, Send later, None or Email.")] = None,
        fulfillment_status: str | None = None,
    ) -> dict[str, Any]:
        """Set the status (or delivery method / fulfillment status) of a sales transaction from the list's row menu. Only
        that field changes: amounts and balances are not recalculated (to void use void_sales_transaction)."""
        changes = compact({"status": one_of(status, ROW_STATUSES, "status"),
                           "delivery_method": one_of(delivery_method, DELIVERY, "delivery_method"),
                           "fulfillment_status": fulfillment_status})
        nothing_to_change(changes, "update_sales_transaction_status")
        await sales_txn(transaction_id)
        updated = await client.patch(f"/sales/transactions/{transaction_id}", changes)
        return result("updated", "Sales transaction", updated, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Void sales transaction"))
    async def void_sales_transaction(transaction_id: Annotated[int, Field(description="Transaction id of the invoice, sales receipt, "
                                                                                       "credit memo, refund or other sales document.")]) -> dict[str, Any]:
        """Void a sales transaction (the form's More > Void, or the list's row Void): status 'Voided', every amount and
        line zeroed, the memo set to 'Voided', and credits that had been applied to a voided invoice given back. The
        record stays in the books; it cannot be undone."""
        detail = await sales_txn(transaction_id)
        if str(detail.get("status") or "").lower() == "voided":
            raise ToolError(f"Transaction {transaction_id} is already voided.")
        voided = await client.post(f"/sales/transactions/{transaction_id}/void")
        return result("voided", detail.get("txn_type") or "Sales transaction", voided, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Delete sales transaction"))
    async def delete_sales_transaction(transaction_id: Annotated[int, Field(description="Transaction id of the invoice, sales receipt, "
                                                                                         "credit memo, refund receipt or other sales document.")]) -> dict[str, Any]:
        """Delete a sales transaction for good (the form's More > Delete or the list's Delete): an invoice, credit memo,
        refund receipt or sales receipt is removed with its lines, its register rows and its transaction; credits it
        had applied are reversed first. To delete an estimate use delete_estimate (the Estimates list's Delete, which
        also removes the estimate record)."""
        detail = await sales_txn(transaction_id)
        if detail.get("txn_type") == "Estimate":
            raise ToolError("This transaction is an estimate: use delete_estimate, which removes the estimate record too.")
        await client.delete(f"/sales/transactions/{transaction_id}")
        return result("deleted", detail.get("txn_type") or "Sales transaction",
                      {"transaction_id": transaction_id, "txn_type": detail.get("txn_type"), "txn_number": detail.get("txn_number")})
