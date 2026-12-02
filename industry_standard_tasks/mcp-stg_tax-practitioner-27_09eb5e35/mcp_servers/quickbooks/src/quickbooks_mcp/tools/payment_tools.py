"""Receive payment (customer payments applied to invoices and credits) and Create statements."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools import _sales
from quickbooks_mcp.tools._common import additive, destructive, read_only, result
from quickbooks_mcp.tools.customer_tools import customer_or_error


class InvoicePayment(BaseModel):
    """Part of the payment applied to one open invoice."""

    invoice_id: Annotated[int, Field(description="Open invoice id, as list_open_invoices returns it.")]
    amount: Annotated[float, Field(description="Amount applied to that invoice (at most its open balance).")]


class CreditApplication(BaseModel):
    """Part of an open credit memo applied with the payment."""

    credit_memo_id: Annotated[int, Field(description="Credit memo id, as list_open_invoices returns it under open_credits.")]
    amount: Annotated[float, Field(description="Credit amount to apply (at most the memo's open balance).")]


class RecipientEmail(BaseModel):
    """The email a statement goes to for one recipient (the screen's editable email cell)."""

    customer_id: Annotated[int, Field(description="Customer id (one of customer_ids).")]
    email: Annotated[str, Field(description="Email for that customer's statement.")]


def _default_statement_start(today: date) -> date:
    """The Create statements screen's default start: a month back, the day before (statementUtils.defaultStartDate)."""
    month, year = (12, today.year - 1) if today.month == 1 else (today.month - 1, today.year)
    day = min(today.day, calendar.monthrange(year, month)[1])
    return date(year, month, 1) + timedelta(days=day - 2)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Open invoices and credits of a customer"))
    async def list_open_invoices(customer_id: Annotated[int, Field(description="Customer id.")]) -> dict[str, Any]:
        """What the Receive payment form lists for a customer: the open invoices (id to apply a payment to, number,
        dates, total, open balance, status), oldest due first, and the open credit memos that can be applied."""
        await customer_or_error(customer_id)
        invoices = await store.fetch("/invoices/outstanding", customer_id=customer_id) or []
        credits = await store.fetch("/credit-memos/outstanding", customer_id=customer_id) or []
        items = [{"invoice_id": row.get("id"), **{k: v for k, v in row.items() if k != "id"}} for row in invoices]
        return {"customer_id": customer_id, "open_invoices": items,
                "open_balance": round(sum(float(row.get("balance_due") or 0) for row in invoices), 2),
                "open_credits": credits}

    @mcp.tool(annotations=read_only("Get received payment"))
    async def get_receive_payment(transaction_id: Annotated[int, Field(description="The payment's transaction id (type Payment in "
                                                                                    "list_sales_transactions).")]) -> dict[str, Any]:
        """One received payment as the Receive payment form reloads it: customer, date, payment method, deposit-to
        account, reference no., amount, memo, and the invoices and credit memos it was applied to."""
        payment = await store.fetch(f"/receive-payments/by-source-txn/{transaction_id}", missing_ok=True)
        if not isinstance(payment, dict) or payment.get("id") != transaction_id:
            raise ToolError(f"Payment not found: transaction {transaction_id} is not a received payment "
                            "(argument 'transaction_id').")
        return payment

    async def open_amounts(customer_id: int, stored: dict[str, Any] | None) -> tuple[dict[int, float], dict[int, float]]:
        """The most each row of the form can take: the open balance of each of the customer's open invoices and open
        credit memos, plus, when a payment is edited, what that payment already applied (the app gives it back before
        applying the new amounts, and the edit form shows it as open)."""
        invoices = {row["id"]: float(row.get("balance_due") or 0)
                    for row in await store.fetch("/invoices/outstanding", customer_id=customer_id) or [] if "id" in row}
        credits = {row["id"]: float(row.get("balance_due") or 0)
                   for row in await store.fetch("/credit-memos/outstanding", customer_id=customer_id) or [] if "id" in row}
        for row in (stored or {}).get("invoice_payments") or []:
            invoices[row["invoice_id"]] = invoices.get(row["invoice_id"], 0.0) + float(row.get("amount") or 0)
        for row in (stored or {}).get("credit_applications") or []:
            credits[row["credit_memo_id"]] = credits.get(row["credit_memo_id"], 0.0) + float(row.get("amount") or 0)
        return invoices, credits

    def check_rows(rows: list[Any], id_field: str, limits: dict[int, float], arg: str, label: str, customer_id: int) -> None:
        """Refuse what the form would not let through: a row for a document the customer has no open balance on, the
        same document twice, or more than its open balance (the form caps each row at it)."""
        seen: set[int] = set()
        for index, row in enumerate(rows):
            doc_id = getattr(row, id_field)
            if row.amount <= 0:
                continue
            if doc_id in seen:
                raise ToolError(f"{arg}[{index}]: {label} {doc_id} is listed twice; give one amount per {label}.")
            seen.add(doc_id)
            if doc_id not in limits:
                raise ToolError(f"{arg}[{index}]: {label} {doc_id} is not an open {label} of customer {customer_id} "
                                "(list_open_invoices lists them).")
            if row.amount > limits[doc_id] + 0.005:
                raise ToolError(f"{arg}[{index}]: {row.amount:.2f} is more than the {limits[doc_id]:.2f} open on {label} "
                                f"{doc_id}.")

    async def build_payment(customer_id: int, payment_date: str | None, payment_method_id: int | None,
                            deposit_to_account_id: int | None, reference_no: str | None, amount_received: float | None,
                            memo: str | None, invoice_payments: list[InvoicePayment] | None,
                            credit_applications: list[CreditApplication] | None,
                            stored: dict[str, Any] | None = None) -> dict[str, Any]:
        await customer_or_error(customer_id)
        applied = [p for p in (invoice_payments or []) if p.amount > 0]
        credits = [c for c in (credit_applications or []) if c.amount > 0]
        if any(p.amount < 0 for p in invoice_payments or []) or any(c.amount < 0 for c in credit_applications or []):
            raise ToolError("Amounts applied must not be negative.")
        open_invoices, open_credits = await open_amounts(customer_id, stored)
        check_rows(applied, "invoice_id", open_invoices, "invoice_payments", "invoice", customer_id)
        check_rows(credits, "credit_memo_id", open_credits, "credit_applications", "credit memo", customer_id)
        total_applied = round(sum(p.amount for p in applied), 2)
        amount = round(float(amount_received), 2) if amount_received is not None else total_applied
        if amount <= 0 and not credits:
            raise ToolError("Give 'amount_received' or at least one entry of 'invoice_payments' with an amount.")
        if total_applied - amount > 0.005:
            raise ToolError(f"The amounts applied to invoices ({total_applied:.2f}) exceed 'amount_received' ({amount:.2f}).")
        await _sales.payment_method_name(payment_method_id)
        if deposit_to_account_id is not None:
            await _sales.account_name(deposit_to_account_id, "deposit_to_account_id")
        return {
            "customer_id": customer_id,
            "payment_date": store.iso_date(payment_date, "payment_date") or await store.today_iso(),
            "payment_method_id": payment_method_id,
            "deposit_to_account_id": deposit_to_account_id if deposit_to_account_id is not None else await _sales.undeposited_funds_id(),
            "reference_no": reference_no or None,
            "amount_received": amount,
            "memo": memo or None,
            "invoice_payments": [p.model_dump() for p in applied],
            **({"credit_applications": [c.model_dump() for c in credits]} if credits else {}),
            "source_txn_id": None,
        }

    @mcp.tool(annotations=additive("Receive payment"))
    async def record_receive_payment(
        customer_id: Annotated[int, Field(description="Customer who paid.")],
        invoice_payments: Annotated[list[InvoicePayment] | None, Field(description="Invoices the payment pays and how much "
                                                                                   "of each (list_open_invoices).")] = None,
        amount_received: Annotated[float | None, Field(description="Amount received; default the sum of invoice_payments. Any "
                                                                   "excess stays on the payment unapplied.")] = None,
        payment_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        payment_method_id: Annotated[int | None, Field(description="Payment method (list_payment_methods).")] = None,
        deposit_to_account_id: Annotated[int | None, Field(description="Deposit-to account; default 'Undeposited Funds' when the "
                                                                       "chart of accounts has it.")] = None,
        reference_no: str | None = None,
        memo: str | None = None,
        credit_applications: Annotated[list[CreditApplication] | None, Field(description="Open credit memos to apply to the "
                                                                                          "same invoices.")] = None,
    ) -> dict[str, Any]:
        """Record a customer payment (+ New > Receive payment > Save). Each invoice's balance goes down by what is
        applied to it (status Paid or Partial), the customer's balance goes down, and the payment posts to the
        deposit-to account against Accounts Receivable. Rows go to the customer's open invoices and credit memos only,
        each at most its open balance (the form caps each row there); a larger amount is refused, not cut down."""
        body = await build_payment(customer_id, payment_date, payment_method_id, deposit_to_account_id, reference_no,
                                   amount_received, memo, invoice_payments, credit_applications)
        created = await client.post("/receive-payments", body) or {}
        return result("created", "Payment", created, transaction_id=created.get("id"))

    @mcp.tool(annotations=destructive("Update received payment"))
    async def update_receive_payment(
        transaction_id: Annotated[int, Field(description="The payment's transaction id.")],
        invoice_payments: Annotated[list[InvoicePayment] | None, Field(description="The invoices and amounts the payment now "
                                                                                   "applies to (replaces the old allocation); "
                                                                                   "default keep the stored allocation.")] = None,
        amount_received: Annotated[float | None, Field(description="New amount received; default the stored amount (or the sum "
                                                                   "of invoice_payments when those are given).")] = None,
        payment_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        payment_method_id: int | None = None,
        deposit_to_account_id: int | None = None,
        reference_no: str | None = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Edit a received payment and save it as the Receive payment form does (the whole payment is sent again; the
        app gives the old allocations back to their invoices and applies the new ones)."""
        stored = await get_receive_payment(transaction_id)
        allocations = invoice_payments
        if allocations is None:
            allocations = [InvoicePayment(invoice_id=p["invoice_id"], amount=p["amount"])
                           for p in stored.get("invoice_payments") or [] if p.get("amount")]
        amount = amount_received
        if amount is None:
            amount = None if invoice_payments is not None else float(stored.get("amount_received") or 0)
        credits = [CreditApplication(credit_memo_id=c["credit_memo_id"], amount=c["amount"])
                   for c in stored.get("credit_applications") or [] if c.get("amount")]
        body = await build_payment(
            stored["customer_id"],
            payment_date or store.iso_date(stored.get("payment_date"), "payment_date"),
            payment_method_id if payment_method_id is not None else stored.get("payment_method_id"),
            deposit_to_account_id if deposit_to_account_id is not None else stored.get("deposit_to_account_id"),
            reference_no if reference_no is not None else stored.get("reference_no"),
            amount, memo if memo is not None else stored.get("memo"), allocations, credits, stored=stored)
        updated = await client.put(f"/receive-payments/{transaction_id}", body) or {}
        return result("updated", "Payment", updated, transaction_id=transaction_id)

    # ── statements ───────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List statements"))
    async def list_statements(
        customer_id: Annotated[int | None, Field(description="Only this customer's statements (the customer page's Statements tab).")] = None,
    ) -> dict[str, Any]:
        """Statements generated so far, newest first: customer, type, statement date, period, email, balance and status
        (Saved / Sent). Also lists the customers the Create statements screen offers by default (those with an open
        balance)."""
        rows = await store.fetch_rows("/statements", "statements")
        if customer_id is not None:
            rows = [row for row in rows if row.get("customer_id") == customer_id]
        candidates = await store.fetch("/statements/candidates") or {}
        return {"total": len(rows), "items": rows, "default_recipients": candidates.get("candidates") or [],
                "default_recipients_balance": candidates.get("total_balance")}

    @mcp.tool(annotations=additive("Create statements"))
    async def create_statements(
        customer_ids: Annotated[list[int], Field(description="Recipients: one statement is made per customer.")],
        statement_type: Annotated[Literal["Balance Forward", "Open Item", "Transaction Statement"],
                                  Field(description="Statement type.")] = "Balance Forward",
        statement_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        start_date: Annotated[str | None, Field(description="Period start YYYY-MM-DD; default a month before the statement date "
                                                            "(Open Item always covers the 365 days before it).")] = None,
        end_date: Annotated[str | None, Field(description="Period end YYYY-MM-DD; default the statement date.")] = None,
        send: Annotated[bool, Field(description="false: Save (status 'Saved'); true: Save and send (status 'Sent').")] = False,
        emails: Annotated[list[RecipientEmail] | None, Field(description="Optional email per recipient; default each "
                                                                         "customer's email.")] = None,
    ) -> dict[str, Any]:
        """Create statements (Sales > Create statements > Save / Save and send): one statement row per recipient with the
        customer's current open balance."""
        if not customer_ids:
            raise ToolError("Select at least one recipient: 'customer_ids' is empty.")
        stmt_date = date.fromisoformat(store.iso_date(statement_date, "statement_date") or await store.today_iso())
        if statement_type == "Open Item":
            start = stmt_date.replace(year=stmt_date.year - 1) if not (stmt_date.month == 2 and stmt_date.day == 29) \
                else date(stmt_date.year - 1, 2, 28)
            end = stmt_date
        else:
            start = date.fromisoformat(store.iso_date(start_date, "start_date")) if start_date else _default_statement_start(stmt_date)
            end = date.fromisoformat(store.iso_date(end_date, "end_date")) if end_date else stmt_date
        if start > end:
            raise ToolError("Start date must be on or before the end date.")
        recipients = []
        for cid in dict.fromkeys(customer_ids):
            customer = await customer_or_error(cid, "customer_ids")
            email = next((e.email for e in emails or [] if e.customer_id == cid), None) or customer.get("email")
            recipients.append({"customer_id": cid, "email": email})
        body = {"statement_type": statement_type, "statement_date": stmt_date.isoformat(), "start_date": start.isoformat(),
                "end_date": end.isoformat(), "send": send, "recipients": recipients}
        created = await client.post("/statements", body) or {}
        return result("created", "Statements", created.get("statements"), count=created.get("total"))
