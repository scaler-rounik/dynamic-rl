"""What the sales forms (invoice, estimate, credit memo, refund receipt, sales receipt) work out in the
browser before they save: line amounts from the product's price, the taxable subtotal, tax, discount
and totals. Each form's own arithmetic is reproduced (they differ slightly), so a tool sends the same
numbers the form would send.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from quickbooks_mcp import store

SALES_RECEIPT_TAX_RATES = {"California (8%)": 8.0, "Tucson (9.10%)": 9.1}


class SalesLine(BaseModel):
    """One product / service line of a sales form."""

    item_id: Annotated[int, Field(description="Product or service id (list_items).")]
    quantity: Annotated[float, Field(description="Quantity (default 1).")] = 1
    rate: Annotated[float | None, Field(description="Unit price; default the product's sales price.")] = None
    amount: Annotated[float | None, Field(description="Line amount; default quantity x rate (the form's Amount cell can be "
                                                      "typed over).")] = None
    description: Annotated[str | None, Field(description="Line description; default the product's description.")] = None
    service_date: Annotated[str | None, Field(description="Service date YYYY-MM-DD (invoice, estimate and sales receipt lines).")] = None
    taxable: Annotated[bool | None, Field(description="Whether sales tax applies to the line; default the product's "
                                                      "taxable setting.")] = None


DiscountType = Literal["percent", "amount"]


async def item_of(item_id: int, where: str) -> dict[str, Any]:
    item = await store.fetch(f"/items/{item_id}", missing_ok=True)
    if not isinstance(item, dict):
        raise ToolError(f"Product/service not found: no item with id {item_id} ({where}). Use list_items.")
    return item


async def resolve_lines(lines: list[SalesLine] | None, *, require_one: bool = True) -> list[dict[str, Any]]:
    """Each line completed the way the form completes it when a product is picked."""
    if not lines:
        if require_one:
            raise ToolError("Argument 'lines' needs at least one product/service line (the form requires one).")
        return []
    out: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        item = await item_of(line.item_id, f"lines[{index}].item_id")
        rate = float(line.rate) if line.rate is not None else float(item.get("sales_price") or 0)
        qty = float(line.quantity)
        amount = float(line.amount) if line.amount is not None else qty * rate
        taxable = line.taxable if line.taxable is not None else (item.get("taxable") is not False)
        out.append({
            "item_id": line.item_id,
            "item_name": item.get("name"),
            "sku": item.get("sku"),
            "description": line.description if line.description is not None else (item.get("description") or ""),
            "quantity": qty,
            "unit_price": rate,
            "amount": round(amount, 2),
            "service_date": store.iso_date(line.service_date, f"lines[{index}].service_date"),
            "taxable": bool(taxable),
        })
    return out


def _discount(subtotal: float, value: float, kind: str) -> float:
    if value < 0:
        raise ToolError("Argument 'discount_value' must not be negative.")
    if kind == "percent" and value > 100:
        raise ToolError("A percent discount cannot be more than 100 (argument 'discount_value').")
    amount = subtotal * value / 100 if kind == "percent" else value
    if amount > subtotal + 0.005 and subtotal > 0:
        raise ToolError("The discount amount can't be greater than the subtotal.")
    return amount


def invoice_totals(lines: list[dict[str, Any]], *, discount_value: float, discount_type: str, tax_percent: float,
                   manual_override: bool, manual_rate: float, manual_amount: float, shipping: float,
                   deposit: float) -> dict[str, float]:
    """InvoiceForm computeTotals."""
    subtotal = sum(line["amount"] for line in lines)
    discount = _discount(subtotal, discount_value, discount_type)
    taxable_lines = sum(line["amount"] for line in lines if line["taxable"])
    ratio = (subtotal - discount) / subtotal if subtotal > 0 else 0
    base = max(0.0, taxable_lines * ratio)
    if manual_override:
        tax = manual_amount if manual_amount > 0 else base * manual_rate / 100
    else:
        tax = base * tax_percent / 100 if base > 0 else 0.0
    total = subtotal - discount + tax + shipping
    if deposit > total + 0.005:
        raise ToolError("The deposit can't be more than the invoice total (argument 'deposit_amount').")
    return {"subtotal": round(subtotal, 2), "discount_amount": round(discount, 2), "tax_amount": round(tax, 2),
            "total": round(total, 2), "balance_due": round(total - deposit, 2)}


def estimate_totals(lines: list[dict[str, Any]], *, discount_value: float, discount_type: str, tax_percent: float,
                    manual_override: bool, manual_rate: float, manual_amount: float, shipping: float) -> dict[str, float]:
    """EstimateFormArea computeEstimateTotals (discount before tax)."""
    subtotal = sum(line["amount"] for line in lines)
    discount = _discount(subtotal, discount_value, discount_type)
    taxable = subtotal - discount
    if manual_override:
        tax = manual_amount if manual_amount > 0 else taxable * manual_rate / 100
    else:
        tax = taxable * tax_percent / 100
    total = taxable + tax + shipping
    return {"subtotal": round(subtotal, 2), "discount_amount": round(discount, 2), "tax_amount": round(tax, 2),
            "total": round(total, 2)}


def credit_totals(lines: list[dict[str, Any]], *, discount_value: float, discount_type: str, tax_percent: float,
                  manual_tax: float | None, shipping: float) -> dict[str, float]:
    """CreditMemoForm / RefundReceiptForm totals (discount before tax)."""
    subtotal = sum(line["amount"] for line in lines)
    discount = _discount(subtotal, discount_value, discount_type)
    taxable_lines = sum(line["amount"] for line in lines if line["taxable"])
    ratio = (subtotal - discount) / subtotal if subtotal > 0 else 0
    base = max(0.0, taxable_lines * ratio)
    tax = (manual_tax if manual_tax is not None else base * tax_percent / 100) if base > 0 else 0.0
    total = max(0.0, subtotal - discount) + tax + shipping
    return {"subtotal": round(subtotal, 2), "discount_amount": round(discount, 2), "tax_amount": round(tax, 2),
            "total": round(total, 2)}


def sales_receipt_totals(lines: list[dict[str, Any]], *, discount_value: float, discount_type: str,
                         tax_percent: float) -> dict[str, float]:
    """SalesReceiptPage totals (discount before tax, taken off the taxable lines)."""
    subtotal = sum(line["amount"] for line in lines)
    discount = _discount(subtotal, discount_value, discount_type)
    taxable = sum(line["amount"] for line in lines if line["taxable"]) - discount
    tax = taxable * tax_percent / 100
    total = subtotal - discount + tax
    return {"subtotal": round(subtotal, 2), "discount_amount": round(discount, 2), "tax_amount": round(tax, 2),
            "total": round(total, 2)}


async def tax_rate(name: str | None) -> tuple[str | None, float]:
    """A rate offered by the forms' tax dropdown (GET /api/tax-rates), by name."""
    if not name:
        return None, 0.0
    rates = await store.fetch_rows("/tax-rates", "tax_rates")
    for rate in rates:
        if str(rate.get("name") or "").strip().lower() == name.strip().lower():
            return rate["name"], float(rate.get("percent") or 0)
    offered = ", ".join(repr(r.get("name")) for r in rates) or "none (no sales tax rate is set up)"
    raise ToolError(f"Argument 'tax_rate_name' must be a rate the form offers: {offered} (got {name!r}).")


async def customer_tax_default(customer: dict[str, Any]) -> tuple[str | None, float]:
    """The rate the form preselects from the customer's default tax code, when that rate is offered."""
    code = customer.get("default_tax_code")
    if not code:
        return None, 0.0
    rates = await store.fetch_rows("/tax-rates", "tax_rates")
    for rate in rates:
        if rate.get("name") == code:
            return rate["name"], float(rate.get("percent") or 0)
    return None, 0.0


TERM_DAYS = {"Due on receipt": 0, "Net 10": 10, "Net 15": 15, "Net 30": 30, "Net 60": 60}


async def term_names() -> list[str]:
    rows = await store.fetch_rows("/terms", "terms")
    return [row["name"] for row in rows if row.get("name")] or list(TERM_DAYS)


def due_from_terms(terms: str | None, invoice_date: str, fallback: str) -> str:
    """The invoice form's due date for a term (it knows Due on receipt and Net 10/15/30/60)."""
    if terms in TERM_DAYS:
        return store.add_days(invoice_date, TERM_DAYS[terms])
    return fallback


async def account_name(account_id: int | None, arg: str) -> str | None:
    if account_id is None:
        return None
    account = await store.fetch(f"/accounts/{account_id}", missing_ok=True)
    if not isinstance(account, dict):
        raise ToolError(f"Account not found: no account with id {account_id} (argument '{arg}'). Use list_accounts.")
    return account.get("name")


async def undeposited_funds_id() -> int | None:
    """The deposit-to account the Receive payment and sales receipt forms preselect: 'Undeposited Funds' when the
    chart of accounts has it (RecordOrChargeCard), else none."""
    for row in await store.fetch_rows("/accounts", "accounts"):
        if row.get("name") == "Undeposited Funds":
            return row.get("id")
    return None


async def payment_method_name(method_id: int | None, arg: str = "payment_method_id") -> str | None:
    if method_id is None:
        return None
    for row in await store.fetch_rows("/payment-methods", "payment_methods"):
        if row.get("id") == method_id:
            return row.get("name")
    raise ToolError(f"Payment method not found: no payment method with id {method_id} (argument '{arg}'). "
                    "Use list_payment_methods.")
