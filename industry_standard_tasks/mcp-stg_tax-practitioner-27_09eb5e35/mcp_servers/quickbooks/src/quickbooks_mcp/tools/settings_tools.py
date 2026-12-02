"""Lists and settings: payment methods and terms, business tax entity, company profile, late fees, invoice column
labels, bookmarks, dashboard widget feedback, Sales overview favourites and the sidebar's pinned apps."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, one_of, read_only, result

SECTIONS = ("business_tax", "late_fees", "invoice_column_labels", "bookmarks", "widget_feedback", "sales_favorites",
            "sidebar_preferences")
ENTITIES = ("sole_proprietor", "partnership", "s_corp", "not_sure")
FREQUENCIES = ("Once per invoice", "Per month", "Per day")
GRACE_PERIODS = ("None", "1 day", "5 days", "7 days", "14 days", "30 days")
WIDGETS = ("profit_and_loss",)
FAVORITE_ACTIONS = ("add-customer", "create-estimate", "create-invoice", "create-sales-receipt", "record-payment",
                    "add-product-or-service", "add-product-or-service-inv")
SIDEBAR_APPS = ("accounting", "expenses", "sales", "customers", "payroll", "team", "time", "inventory", "sales-tax",
                "business-tax", "lending", "marketing")
LABEL_FIELDS = ("service_date", "product_service", "sku", "description", "qty", "rate", "amount")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Workspace settings"))
    async def get_workspace_settings(
        section: Annotated[str, Field(description="Which settings page to read: business_tax (entity type, options, this year's "
                                                  "overview), late_fees, invoice_column_labels, bookmarks, widget_feedback, "
                                                  "sales_favorites (Sales overview create actions) or sidebar_preferences (pinned apps).")],
    ) -> dict[str, Any]:
        """Read one settings page of the workspace (each is a separate panel in the app)."""
        part = one_of(section, SECTIONS, "section")
        if part == "business_tax":
            return {"settings": await store.fetch("/business-tax/settings"),
                    "entity_options": (await store.fetch("/business-tax/entity-types") or {}).get("options"),
                    "overview": await store.fetch("/business-tax/overview")}
        if part == "late_fees":
            return await store.fetch("/late-fee-settings") or {}
        if part == "invoice_column_labels":
            return await store.fetch("/invoice-column-labels") or {}
        if part == "bookmarks":
            rows = await store.fetch_rows("/bookmarks", "bookmarks")
            return {"total": len(rows), "items": rows}
        if part == "widget_feedback":
            rows = await store.fetch_rows("/widget-feedback", "feedback")
            return {"total": len(rows), "items": rows}
        if part == "sales_favorites":
            data = await store.fetch("/sales/overview/favorites") or {}
            return {"favorites": data.get("favorites") or [], "available_actions": list(FAVORITE_ACTIONS)}
        data = await store.fetch("/preferences") or {}
        return {**data, "available_apps": list(SIDEBAR_APPS)}

    # ── lists used by the forms ──────────────────────────────────────────
    @mcp.tool(annotations=additive("Add payment method"))
    async def create_payment_method(
        name: Annotated[str, Field(description="Payment method name, e.g. 'Wire transfer'.")],
        is_credit_card: Annotated[bool, Field(description="Whether it is a credit card.")] = False,
    ) -> dict[str, Any]:
        """Add a payment method (the payment-method field's 'Add new' dialog)."""
        text = name.strip()
        if not text:
            raise ToolError("Argument 'name' is required and cannot be blank.")
        existing = await store.fetch_rows("/payment-methods", "payment_methods")
        if any(str(r.get("name") or "").strip().lower() == text.lower() for r in existing):
            raise ToolError(f"A payment method named {text!r} already exists.")
        created = await client.post("/payment-methods", {"name": text, "is_credit_card": is_credit_card}) or {}
        return result("created", "Payment method", created, id=created.get("id"))

    def term_fields(due_type: str, due_days: int | None, day_of_month: int | None, days_of_due_date: int | None) -> dict[str, Any]:
        if due_type == "fixed":
            if due_days is None or due_days < 0:
                raise ToolError("A fixed term needs 'due_days' (0 or more): due in N days.")
            return {"due_type": "fixed", "due_days": due_days, "day_of_month": None, "days_of_due_date": None}
        if day_of_month is None or not 1 <= day_of_month <= 31:
            raise ToolError("A day-of-month term needs 'day_of_month' between 1 and 31.")
        if days_of_due_date is not None and days_of_due_date < 0:
            raise ToolError("'days_of_due_date' must be 0 or more.")
        return {"due_type": "day_of_month", "due_days": None, "day_of_month": day_of_month, "days_of_due_date": days_of_due_date}

    @mcp.tool(annotations=additive("Add payment term"))
    async def create_payment_term(
        name: Annotated[str, Field(description="Term name, e.g. 'Net 45'.")],
        due_type: Annotated[Literal["fixed", "day_of_month"], Field(description="fixed: due in N days; day_of_month: due on a day of the month.")] = "fixed",
        due_days: Annotated[int | None, Field(description="Due in N days (fixed).")] = None,
        day_of_month: Annotated[int | None, Field(description="Due on this day of the month (day_of_month).")] = None,
        days_of_due_date: Annotated[int | None, Field(description="Due the next month if issued within N days of the due date.")] = None,
        discount_days: Annotated[int | None, Field(description="Early payment discount: paid within N days.")] = None,
        discount_percent: Annotated[float | None, Field(description="Early payment discount percent.")] = None,
    ) -> dict[str, Any]:
        """Add a payment term from an invoice's Terms field (New term panel); the term also appears in the plain term
        names list."""
        if not name.strip():
            raise ToolError("Argument 'name' is required and cannot be blank.")
        body = {"name": name.strip(), **term_fields(due_type, due_days, day_of_month, days_of_due_date),
                "discount_days": discount_days, "discount_percent": discount_percent}
        created = await client.post("/payment-terms", body) or {}
        return result("created", "Payment term", created, id=created.get("id"))

    @mcp.tool(annotations=additive("Add term from the bill form"))
    async def create_term(
        name: Annotated[str, Field(description="Term name, e.g. 'Net 45'.")],
        due_type: Annotated[Literal["fixed", "day_of_month"], Field(description="fixed or day_of_month.")] = "fixed",
        due_days: Annotated[int | None, Field(description="Due in N days (fixed).")] = None,
        day_of_month: Annotated[int | None, Field(description="Due on this day of the month.")] = None,
        days_of_due_date: Annotated[int | None, Field(description="Due the next month if issued within N days of the due date.")] = None,
    ) -> dict[str, Any]:
        """Add a term from a bill or expense form's Terms field ('+ Add new' > New term panel). The term is also mirrored
        into the payment terms with its due rule."""
        if not name.strip():
            raise ToolError("Argument 'name' is required and cannot be blank.")
        body = {"name": name.strip(), **term_fields(due_type, due_days, day_of_month, days_of_due_date)}
        created = await client.post("/terms", body) or {}
        return result("created", "Term", created, id=created.get("id"))

    # ── settings ─────────────────────────────────────────────────────────
    @mcp.tool(annotations=destructive("Set business entity"))
    async def set_business_entity(
        business_entity: Annotated[str, Field(description="sole_proprietor, partnership, s_corp or not_sure (C corporation and "
                                                          "nonprofit are not selectable).")],
    ) -> dict[str, Any]:
        """Choose the company's tax filing entity type (Taxes > Business tax > entity form)."""
        value = one_of(business_entity, ENTITIES, "business_entity")
        updated = await client.put("/business-tax/settings", {"business_entity": value})
        return result("updated", "Business tax settings", updated)

    @mcp.tool(annotations=destructive("Update company info"))
    async def update_company_info(
        name: Annotated[str | None, Field(description="Company name.")] = None,
        email: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        address_line1: str | None = None,
        city: str | None = None,
        state: str | None = None,
        zip_code: str | None = None,
        public_address_line: Annotated[str | None, Field(description="Customer-facing address line.")] = None,
        public_city: str | None = None,
        public_state: str | None = None,
        public_zip_code: str | None = None,
        receipt_email_prefix: Annotated[str | None, Field(description="Receipts email settings: forwarding address prefix.")] = None,
        receipt_email_allow_everyone: Annotated[bool | None, Field(description="Receipts email settings: accept receipts from anyone.")] = None,
    ) -> dict[str, Any]:
        """Edit the company profile (invoice form > Edit company, or Receipts > Email settings). Only the fields passed
        change."""
        changes = compact({"name": name, "email": email, "phone": phone, "website": website, "address_line1": address_line1,
                           "city": city, "state": state, "zip_code": zip_code, "public_address_line": public_address_line,
                           "public_city": public_city, "public_state": public_state, "public_zip_code": public_zip_code,
                           "receipt_email_prefix": receipt_email_prefix,
                           "receipt_email_allow_everyone": receipt_email_allow_everyone})
        nothing_to_change(changes, "update_company_info")
        if name is not None and not name.strip():
            raise ToolError("Argument 'name' cannot be blank.")
        updated = await client.patch("/company", {k: (None if v == "" else v) for k, v in changes.items()})
        return result("updated", "Company", updated)

    @mcp.tool(annotations=destructive("Save late fee settings"))
    async def save_late_fee_settings(
        enabled: Annotated[bool | None, Field(description="Apply late fees to overdue invoices.")] = None,
        fee_type: Annotated[Literal["flat", "percent"] | None, Field(description="flat amount or percent of the balance.")] = None,
        amount: Annotated[float | None, Field(description="Flat fee amount.")] = None,
        rate: Annotated[float | None, Field(description="Percent rate.")] = None,
        frequency: Annotated[str | None, Field(description="Once per invoice, Per month or Per day.")] = None,
        grace_period: Annotated[str | None, Field(description="None, 1 day, 5 days, 7 days, 14 days or 30 days.")] = None,
        apply_sales_tax: bool | None = None,
        apply_upfront_flat_fee: bool | None = None,
    ) -> dict[str, Any]:
        """Save the late fee settings (invoice form > Manage > Late fees > Save). Fields not passed keep their saved value;
        the dialog saves the whole set."""
        current = await store.fetch("/late-fee-settings") or {}
        given = compact({"enabled": enabled, "type": fee_type, "amount": amount, "rate": rate,
                         "frequency": one_of(frequency, FREQUENCIES, "frequency"),
                         "grace_period": one_of(grace_period, GRACE_PERIODS, "grace_period"),
                         "apply_sales_tax": apply_sales_tax, "apply_upfront_flat_fee": apply_upfront_flat_fee})
        nothing_to_change(given, "save_late_fee_settings")
        body = {key: given.get(key, current.get(key)) for key in ("enabled", "type", "amount", "rate", "frequency",
                                                                   "grace_period", "apply_sales_tax", "apply_upfront_flat_fee")}
        if any(float(body.get(key) or 0) < 0 for key in ("amount", "rate")):
            raise ToolError("'amount' and 'rate' must not be negative.")
        saved = await client.post("/late-fee-settings", body)
        return result("saved", "Late fee settings", saved)

    @mcp.tool(annotations=destructive("Rename invoice columns"))
    async def update_invoice_column_labels(
        service_date: str | None = None,
        product_service: str | None = None,
        sku: str | None = None,
        description: str | None = None,
        qty: str | None = None,
        rate: str | None = None,
        amount: str | None = None,
    ) -> dict[str, Any]:
        """Rename invoice column labels (invoice form > Manage > Edit labels > Save). Only the labels passed change; a label
        cannot be empty."""
        changes = compact({"service_date": service_date, "product_service": product_service, "sku": sku,
                           "description": description, "qty": qty, "rate": rate, "amount": amount})
        nothing_to_change(changes, "update_invoice_column_labels")
        empty = [key for key, value in changes.items() if not str(value).strip()]
        if empty:
            raise ToolError(f"Labels cannot be empty: {', '.join(empty)}.")
        updated = await client.patch("/invoice-column-labels", {k: v.strip() for k, v in changes.items()})
        return result("updated", "Invoice column labels", updated)

    @mcp.tool(annotations=additive("Bookmark a page"))
    async def create_bookmark(
        label: Annotated[str, Field(description="Bookmark label.")],
        href: Annotated[str, Field(description="Page path within the app, e.g. '/app/invoices' or '/accounting/chart-of-accounts'.")],
    ) -> dict[str, Any]:
        """Bookmark a page (the sidebar's bookmark star > Save)."""
        if not label.strip():
            raise ToolError("Argument 'label' is required and cannot be blank.")
        if not href.startswith("/"):
            raise ToolError("Argument 'href' must be a page path of the app starting with '/'.")
        created = await client.post("/bookmarks", {"label": label.strip(), "href": href}) or {}
        return result("created", "Bookmark", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Remove bookmark"))
    async def delete_bookmark(bookmark_id: Annotated[int, Field(description="Bookmark id (get_workspace_settings section bookmarks).")]) -> dict[str, Any]:
        """Remove a bookmark from the sidebar."""
        rows = await store.fetch_rows("/bookmarks", "bookmarks")
        row = next((r for r in rows if r.get("id") == bookmark_id), None)
        if row is None:
            raise ToolError(f"Bookmark not found: no bookmark with id {bookmark_id} (argument 'bookmark_id').")
        await client.delete(f"/bookmarks/{bookmark_id}")
        return result("deleted", "Bookmark", {"id": bookmark_id, "label": row.get("label")})

    @mcp.tool(annotations=additive("Send widget feedback"))
    async def submit_widget_feedback(
        rating: Annotated[Literal["up", "down"], Field(description="Thumbs up or thumbs down.")],
        widget: Annotated[str, Field(description="Dashboard widget with a feedback bar: profit_and_loss.")] = "profit_and_loss",
        comment: Annotated[str | None, Field(description="Optional comment (up to 2000 characters).")] = None,
    ) -> dict[str, Any]:
        """Send feedback on a home dashboard widget (thumbs up / down in its feedback bar, optional comment > Send)."""
        key = one_of(widget, WIDGETS, "widget")
        created = await client.post("/widget-feedback", {"widget": key, "rating": rating, "comment": comment or None}) or {}
        return result("created", "Widget feedback", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Save Sales overview favorites"))
    async def save_favorite_actions(
        favorites: Annotated[list[str], Field(description="Create actions to pin, in order: add-customer, create-estimate, "
                                                          "create-invoice, create-sales-receipt, record-payment, "
                                                          "add-product-or-service, add-product-or-service-inv.")],
    ) -> dict[str, Any]:
        """Set the favourite create actions shown on the Sales overview (Customize > Save); replaces the saved list."""
        ordered = [one_of(item, FAVORITE_ACTIONS, "favorites") for item in favorites]
        if len(set(ordered)) != len(ordered):
            raise ToolError("'favorites' names an action more than once.")
        saved = await client.post("/sales/overview/favorites", {"favorites": ordered})
        return result("saved", "Favorites", saved)

    @mcp.tool(annotations=destructive("Save sidebar preferences"))
    async def save_sidebar_preferences(
        pinned_ids: Annotated[list[str], Field(description="Apps pinned in the sidebar, in order: accounting, expenses, sales, "
                                                           "customers, payroll, team, time, inventory, sales-tax, business-tax, "
                                                           "lending, marketing.")],
        section_order: Annotated[list[str] | None, Field(description="Order of every sidebar app (default: the pinned apps "
                                                                     "first, then the rest in their usual order).")] = None,
    ) -> dict[str, Any]:
        """Save the sidebar customization (Customize > pin / reorder apps > Save)."""
        pinned = [one_of(item, SIDEBAR_APPS, "pinned_ids") for item in pinned_ids]
        order = [one_of(item, SIDEBAR_APPS, "section_order") for item in section_order] if section_order is not None \
            else pinned + [app for app in SIDEBAR_APPS if app not in pinned]
        saved = await client.post("/preferences", {"pinned_ids": pinned, "section_order": order})
        return result("saved", "Preferences", saved)
