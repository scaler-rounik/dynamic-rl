"""Status, global search, company profile, lookups and the home dashboard."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from quickbooks_mcp import store
from quickbooks_mcp.tools._common import read_only, require_text

_SEARCH_KINDS = ("transactions", "contacts", "reports", "jump_to")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Backend status and workspace date"))
    async def get_backend_status() -> dict[str, Any]:
        """Report whether the QuickBooks app is reachable, who the app's signed-in user is (every write is
        made as this user) and the workspace's current date (`backend_today`). The workspace date is the
        app's own clock, NOT the terminal's: use it for 'today', 'this month', 'overdue' and default dates.
        Also names the company file (one company: the books of this QuickBooks file)."""
        health = await store.fetch("/health")
        clock = await store.clock()
        user = await store.current_user()
        company = await store.fetch("/company")
        return {
            "backend_status": (health or {}).get("status", "unknown"),
            "backend_today": clock.get("today"),
            "backend_now": clock.get("reference_current_timestamp"),
            "current_user": {
                "id": user.get("id"),
                "display_name": user.get("display_name"),
                "first_name": user.get("first_name"),
                "last_name": user.get("last_name"),
            },
            "features": user.get("features"),
            "company": {"id": (company or {}).get("id"), "name": (company or {}).get("name"),
                        "legal_name": (company or {}).get("legal_name")},
        }

    @mcp.tool(annotations=read_only("Search records"))
    async def search_records(
        query: Annotated[str, Field(description="Text to look for: a customer or vendor name, a document number "
                                                "(invoice no., bill no.), an amount, or words such as 'invoice 1505'.")],
    ) -> dict[str, Any]:
        """The top-bar global search: finds transactions (up to 6), customers / vendors (up to 5), reports and
        pages matching the text, each with its id. Use it to find one record quickly; use the list_* tools to
        see every match."""
        text = require_text(query, "query")
        data = await store.fetch("/search", q=text) or {}
        out: dict[str, Any] = {"query": text}
        for key in _SEARCH_KINDS:
            out[key] = data.get(key) or []
        out["jump_to_total"] = data.get("jump_to_total")
        if not any(out[key] for key in _SEARCH_KINDS):
            out["note"] = ("Nothing matched. The search looks at transaction numbers, names, memos and amounts, "
                           "customer and vendor names and report titles; try a shorter text or a list_* tool.")
        return out

    @mcp.tool(annotations=read_only("Company information"))
    async def get_company_info() -> dict[str, Any]:
        """The company profile as the Edit company drawer shows it: name, legal name, email, phone, website,
        address, the public (customer-facing) address and the receipt-email settings."""
        return await store.fetch("/company") or {}

    @mcp.tool(annotations=read_only("Payment methods"))
    async def list_payment_methods() -> dict[str, Any]:
        """Payment methods offered in the payment-method dropdowns (Cash, Check, Visa, ...), with whether each
        is a credit card."""
        rows = await store.fetch_rows("/payment-methods", "payment_methods")
        return {"total": len(rows), "items": rows}

    @mcp.tool(annotations=read_only("Payment terms"))
    async def list_payment_terms() -> dict[str, Any]:
        """Payment terms (Net 30, Due on receipt, ...) with their due rule (fixed days or day of month) and early
        payment discount, plus the plain term names the invoice / bill Terms dropdowns list."""
        rows = await store.fetch_rows("/payment-terms", "terms")
        names = await store.fetch_rows("/terms", "terms")
        return {"total": len(rows), "items": rows, "term_names": [row.get("name") for row in names]}

    @mcp.tool(annotations=read_only("Customer types"))
    async def list_customer_types() -> dict[str, Any]:
        """Customer types offered in the customer drawer's 'Customer type' field."""
        rows = await store.fetch_rows("/customer-types", "customer_types")
        return {"total": len(rows), "items": rows}

    @mcp.tool(annotations=read_only("Sales tax rates"))
    async def list_tax_rates() -> dict[str, Any]:
        """Sales tax rates the invoice, estimate, credit memo and refund forms offer in their tax dropdown. A form
        can only apply a rate listed here (or a manual override where the tool offers one)."""
        rows = await store.fetch_rows("/tax-rates", "tax_rates")
        out: dict[str, Any] = {"total": len(rows), "items": rows}
        if not rows:
            out["note"] = "No sales tax rate is set up, so the sales forms apply no tax unless a manual tax is given."
        return out

    @mcp.tool(annotations=read_only("Home dashboard"))
    async def get_dashboard() -> dict[str, Any]:
        """The home page's business overview: income, expenses and net income totals, payments this week, open and
        overdue invoices (count and amount) and the most recent transactions."""
        return await store.fetch("/dashboard") or {}
