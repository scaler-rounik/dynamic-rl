"""Customers: the customer list, the customer page, the customer drawer, reminders, customer types."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import (
    additive,
    blank_to_none,
    compact,
    destructive,
    nothing_to_change,
    one_of,
    read_only,
    require_found,
    require_text,
    result,
)

DELIVERY = ("Print later", "Send later", "None", "Use company default")
TAX_CODES = ("Use company default", "California (8%)", "Tucson (9.10%)")
_LIST_FIELDS = ("id", "display_name", "company_name", "first_name", "last_name", "email", "phone", "mobile",
                "billing_address", "balance", "is_active", "is_sub_customer", "parent_id", "customer_type",
                "payment_terms")
_CARD_FILTERS = ("estimates", "unbilled_income", "overdue_invoices", "open_invoices", "recently_paid")
_ADDRESS_PARTS = ("street1", "street2", "city", "state", "zip", "country")


def _compose(parts: dict[str, Any], prefix: str) -> str:
    """The composite address the customer panel saves (AddCustomerPanel): street 1, street 2 and 'city state zip',
    joined by spaces (the country is not part of it)."""
    get = lambda key: str(parts.get(f"{prefix}_{key}") or "")  # noqa: E731
    city_line = " ".join(value for value in (get("city"), get("state"), get("zip")) if value)
    return " ".join(value for value in (get("street1"), get("street2"), city_line) if value)


async def customer_or_error(customer_id: int, arg: str = "customer_id") -> dict[str, Any]:
    return await require_found(f"/customers/{customer_id}", "Customer", arg, customer_id)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List customers"))
    async def list_customers(
        search: Annotated[str | None, Field(description="Part of the display name or company name.")] = None,
        status: Annotated[Literal["active", "inactive", "all"], Field(description="Which customers: active "
                                                                               "(the list page's default), inactive or all.")] = "active",
        card_filter: Annotated[str | None, Field(description="A money-bar card of the Customers page: estimates, "
                                                             "unbilled_income, overdue_invoices, open_invoices, recently_paid.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Customers list: display name, company, contact details, billing address and open balance (the sum of
        unpaid, non-voided invoices), sorted by display name. Returns one page; `total` counts every match."""
        store.check_page(limit, offset)
        card = one_of(card_filter, _CARD_FILTERS, "card_filter")
        params = {"is_active": {"active": "true", "inactive": "false"}.get(status), "search": search, "filter_type": card}
        rows = await store.fetch_rows("/customers", "customers", **params)
        return store.paginate(rows, select=_LIST_FIELDS, limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get customer"))
    async def get_customer(customer_id: Annotated[int, Field(description="Customer id.")]) -> dict[str, Any]:
        """One customer as the customer page shows it: every field of the customer drawer (names, contact details,
        billing and shipping address, payment and tax settings, notes field, sub-customer link) plus the header's
        open balance and overdue amount. Notes-tab notes, tasks and transactions have their own tools
        (list_customer_notes, list_tasks, list_sales_transactions with customer_id)."""
        customer = await customer_or_error(customer_id)
        summary = await store.fetch(f"/customers/{customer_id}/summary") or {}
        return {**customer, "open_balance": summary.get("open_balance"), "overdue_payment": summary.get("overdue_payment")}

    @mcp.tool(annotations=additive("Create customer"))
    async def create_customer(
        display_name: Annotated[str, Field(description="Display name (required, shown everywhere the customer appears).")],
        title: str | None = None,
        first_name: str | None = None,
        middle_name: str | None = None,
        last_name: str | None = None,
        suffix: str | None = None,
        company_name: str | None = None,
        email: Annotated[str | None, Field(description="Email; several may be separated by commas.")] = None,
        cc_email: str | None = None,
        bcc_email: str | None = None,
        phone: str | None = None,
        mobile: str | None = None,
        fax: str | None = None,
        other_phone: str | None = None,
        website: str | None = None,
        check_name: Annotated[str | None, Field(description="Name to print on checks.")] = None,
        billing_street1: str | None = None,
        billing_street2: str | None = None,
        billing_city: str | None = None,
        billing_state: str | None = None,
        billing_zip: str | None = None,
        billing_country: str | None = None,
        shipping_same_as_billing: Annotated[bool, Field(description="Ship to the billing address (default).")] = True,
        shipping_street1: str | None = None,
        shipping_street2: str | None = None,
        shipping_city: str | None = None,
        shipping_state: str | None = None,
        shipping_zip: str | None = None,
        shipping_country: str | None = None,
        notes: Annotated[str | None, Field(description="The drawer's Notes field.")] = None,
        is_sub_customer: bool = False,
        parent_id: Annotated[int | None, Field(description="Parent customer id (with is_sub_customer).")] = None,
        bill_parent_customer: bool = True,
        primary_payment_method: Annotated[str | None, Field(description="A payment method name (list_payment_methods).")] = None,
        payment_terms: Annotated[str | None, Field(description="A term name (list_payment_terms), e.g. 'Net 30'.")] = None,
        sales_form_delivery: Annotated[str | None, Field(description="Print later, Send later, None or Use company default.")] = None,
        language: str = "English",
        credit_limit: float = 0.0,
        customer_type: Annotated[str | None, Field(description="A customer type name (list_customer_types).")] = None,
        is_taxable: bool = True,
        default_tax_code: Annotated[str | None, Field(description="Use company default, California (8%) or Tucson (9.10%).")] = None,
        exemption_details: str | None = None,
        opening_balance: Annotated[float, Field(description="Opening balance; above 0 the app also creates an "
                                                            "Opening Balance invoice for it.")] = 0.0,
        opening_balance_date: Annotated[str | None, Field(description="As-of date of the opening balance, YYYY-MM-DD.")] = None,
        email_marketing_consent: bool = False,
    ) -> dict[str, Any]:
        """Add a customer, as the customer panel's Save does (Customers > New customer). The billing and shipping address
        are also stored as one composite text built from their parts, the way the panel composes them."""
        name = require_text(display_name, "display_name")
        if is_sub_customer and not parent_id:
            raise ToolError("A sub-customer needs 'parent_id' (the drawer requires a parent customer).")
        if parent_id:
            await customer_or_error(parent_id, "parent_id")
        body: dict[str, Any] = {
            "display_name": name, "title": title, "first_name": first_name, "middle_name": middle_name,
            "last_name": last_name, "suffix": suffix, "company_name": company_name, "email": email,
            "cc_email": cc_email, "bcc_email": bcc_email, "phone": phone, "mobile": mobile, "fax": fax,
            "other_phone": other_phone, "website": website, "check_name": check_name,
            "billing_street1": billing_street1, "billing_street2": billing_street2, "billing_city": billing_city,
            "billing_state": billing_state, "billing_zip": billing_zip, "billing_country": billing_country,
            "shipping_same_as_billing": shipping_same_as_billing,
            "shipping_street1": shipping_street1, "shipping_street2": shipping_street2,
            "shipping_city": shipping_city, "shipping_state": shipping_state, "shipping_zip": shipping_zip,
            "shipping_country": shipping_country, "notes": notes, "is_sub_customer": is_sub_customer,
            "parent_id": parent_id if is_sub_customer else None, "bill_parent_customer": bill_parent_customer,
            "primary_payment_method": primary_payment_method, "payment_terms": payment_terms,
            "sales_form_delivery": one_of(sales_form_delivery, DELIVERY, "sales_form_delivery"),
            "language": language, "credit_limit": credit_limit, "customer_type": customer_type,
            "is_taxable": is_taxable, "default_tax_code": one_of(default_tax_code, TAX_CODES, "default_tax_code"),
            "exemption_details": exemption_details, "opening_balance": opening_balance,
            "opening_balance_date": store.iso_date(opening_balance_date, "opening_balance_date"),
            "email_marketing_consent": email_marketing_consent,
        }
        billing = _compose(body, "billing")
        body["billing_address"] = billing or None
        body["shipping_address"] = (billing if shipping_same_as_billing else _compose(body, "shipping")) or None
        if shipping_same_as_billing:
            # The panel sends no shipping parts while "same as billing" is ticked.
            for part in _ADDRESS_PARTS:
                body[f"shipping_{part}"] = None
        if not is_sub_customer:
            body["is_sub_customer"] = None
        created = await client.post("/customers", compact(body))
        return result("created", "Customer", created, id=(created or {}).get("id"))

    @mcp.tool(annotations=destructive("Update customer"))
    async def update_customer(
        customer_id: Annotated[int, Field(description="Customer id.")],
        display_name: str | None = None,
        title: str | None = None,
        first_name: str | None = None,
        middle_name: str | None = None,
        last_name: str | None = None,
        suffix: str | None = None,
        company_name: str | None = None,
        email: str | None = None,
        cc_email: str | None = None,
        bcc_email: str | None = None,
        phone: str | None = None,
        mobile: str | None = None,
        fax: str | None = None,
        other_phone: str | None = None,
        website: str | None = None,
        check_name: str | None = None,
        billing_street1: str | None = None,
        billing_street2: str | None = None,
        billing_city: str | None = None,
        billing_state: str | None = None,
        billing_zip: str | None = None,
        billing_country: str | None = None,
        shipping_same_as_billing: bool | None = None,
        shipping_street1: str | None = None,
        shipping_street2: str | None = None,
        shipping_city: str | None = None,
        shipping_state: str | None = None,
        shipping_zip: str | None = None,
        shipping_country: str | None = None,
        notes: str | None = None,
        is_sub_customer: bool | None = None,
        parent_id: int | None = None,
        bill_parent_customer: bool | None = None,
        primary_payment_method: str | None = None,
        payment_terms: str | None = None,
        sales_form_delivery: Annotated[str | None, Field(description="Print later, Send later, None or Use company default.")] = None,
        language: str | None = None,
        credit_limit: float | None = None,
        customer_type: str | None = None,
        is_taxable: bool | None = None,
        default_tax_code: Annotated[str | None, Field(description="Use company default, California (8%) or Tucson (9.10%).")] = None,
        exemption_details: str | None = None,
        email_marketing_consent: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a customer (customer page > Edit). Only the fields passed change; "" clears a text field. When an address
        part changes, the composite billing / shipping address is rebuilt from the stored and new parts, as the panel
        does. To deactivate use set_customer_active."""
        current = await customer_or_error(customer_id)
        changes = compact({
            "display_name": display_name, "title": title, "first_name": first_name, "middle_name": middle_name,
            "last_name": last_name, "suffix": suffix, "company_name": company_name, "email": email,
            "cc_email": cc_email, "bcc_email": bcc_email, "phone": phone, "mobile": mobile, "fax": fax,
            "other_phone": other_phone, "website": website, "check_name": check_name,
            "billing_street1": billing_street1, "billing_street2": billing_street2, "billing_city": billing_city,
            "billing_state": billing_state, "billing_zip": billing_zip, "billing_country": billing_country,
            "shipping_same_as_billing": shipping_same_as_billing, "shipping_street1": shipping_street1,
            "shipping_street2": shipping_street2, "shipping_city": shipping_city, "shipping_state": shipping_state,
            "shipping_zip": shipping_zip, "shipping_country": shipping_country, "notes": notes,
            "is_sub_customer": is_sub_customer, "parent_id": parent_id, "bill_parent_customer": bill_parent_customer,
            "primary_payment_method": primary_payment_method, "payment_terms": payment_terms,
            "sales_form_delivery": one_of(sales_form_delivery or None, DELIVERY, "sales_form_delivery") if sales_form_delivery else sales_form_delivery,
            "language": language, "credit_limit": credit_limit, "customer_type": customer_type,
            "is_taxable": is_taxable,
            "default_tax_code": one_of(default_tax_code or None, TAX_CODES, "default_tax_code") if default_tax_code else default_tax_code,
            "exemption_details": exemption_details, "email_marketing_consent": email_marketing_consent,
        })
        nothing_to_change(changes, "update_customer")
        if display_name is not None:
            require_text(display_name, "display_name")
        if parent_id:
            await customer_or_error(parent_id, "parent_id")
        changes = blank_to_none(changes)
        merged = {**current, **changes}
        touched = {key.split("_", 1)[1] for key in changes if key.startswith(("billing_", "shipping_"))}
        if touched & set(_ADDRESS_PARTS) or "shipping_same_as_billing" in changes:
            # The panel omits an address it cannot compose (seeded customers often hold only the composite text).
            billing = _compose(merged, "billing")
            if billing:
                changes["billing_address"] = billing
            same = merged.get("shipping_same_as_billing")
            shipping = billing if same else _compose(merged, "shipping")
            if shipping:
                changes["shipping_address"] = shipping
        updated = await client.patch(f"/customers/{customer_id}", changes)
        return result("updated", "Customer", updated, id=customer_id)

    @mcp.tool(annotations=destructive("Make customer active or inactive"))
    async def set_customer_active(
        customer_id: Annotated[int, Field(description="Customer id.")],
        active: Annotated[bool, Field(description="false: 'Make inactive' on the customer page (the customer is "
                                                  "kept, not deleted); true: make an inactive customer active again.")],
    ) -> dict[str, Any]:
        """Make a customer inactive (the customer page's 'Make inactive' confirmation) or active again."""
        await customer_or_error(customer_id)
        updated = await client.patch(f"/customers/{customer_id}", {"is_active": active})
        return result("updated", "Customer", {"id": customer_id, "display_name": (updated or {}).get("display_name"),
                                              "is_active": (updated or {}).get("is_active")}, id=customer_id)

    @mcp.tool(annotations=additive("Send payment reminder"))
    async def send_customer_reminder(
        customer_id: Annotated[int, Field(description="Customer id.")],
        subject: Annotated[str | None, Field(description="Subject; default 'Reminder: Your payment to <company> is due'.")] = None,
        message: Annotated[str | None, Field(description="Message body; default is the modal's standard reminder text.")] = None,
    ) -> dict[str, Any]:
        """Send a payment reminder to a customer (the customer page's Send reminder modal). It goes to the
        customer's email on file, and the app records it."""
        customer = await customer_or_error(customer_id)
        email = (customer.get("email") or "").strip()
        if not email:
            raise ToolError("This customer has no email on file; add one with update_customer first "
                            "(the reminder goes to the customer's email).")
        company = (await store.fetch("/company") or {}).get("name") or ""
        name = customer.get("display_name") or ""
        body = {
            "email": email,
            "subject": subject if subject is not None else f"Reminder: Your payment to {company} is due",
            "message": message if message is not None else (
                f"Dear {name},\n\nWe're sending a reminder to let you know that invoice [Invoice No.] has not been "
                f"paid. If you already paid this invoice or have any questions, let us know!\n\nHave a great day!\n{company}"),
        }
        sent = await client.post(f"/customers/{customer_id}/send-reminder", body)
        return result("sent", "Reminder", {"customer_id": customer_id, **body}, success=(sent or {}).get("success"))

    @mcp.tool(annotations=additive("Create customer type"))
    async def create_customer_type(
        name: Annotated[str, Field(description="Name of the new customer type, e.g. 'Non-profit'.")],
    ) -> dict[str, Any]:
        """Add a customer type (the '+ Add <name>' option of the drawer's Customer type field)."""
        text = require_text(name, "name")
        existing = await store.fetch_rows("/customer-types", "customer_types")
        if any(str(row.get("name") or "").strip().lower() == text.lower() for row in existing):
            raise ToolError(f"A customer type named {text!r} already exists (the field offers it instead of 'Add').")
        created = await client.post("/customer-types", {"name": text})
        return result("created", "Customer type", created, id=(created or {}).get("id"))
