"""Vendors: the vendor list, the vendor page and its transaction list, the vendor panel, merging."""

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

_LIST_FIELDS = ("id", "display_name", "company_name", "email", "phone", "street_address_1", "city", "state",
                "zip_code", "address", "open_balance", "track_1099", "is_active", "terms",
                "open_purchase_orders", "po_amount")
_CARD_FILTERS = ("unbilled", "overdue", "open_bills", "paid")
_TXN_TYPES = ("all", "bill", "bill_payment", "expense", "check", "purchase_order", "vendor_credit")
_DATE_FILTERS = ("today", "yesterday", "this_week", "this_month", "last_week", "last_month", "last_3_months",
                 "last_6_months", "last_12_months", "last_year", "this_year", "year_to_date", "all")


async def vendor_or_error(vendor_id: int, arg: str = "vendor_id") -> dict[str, Any]:
    return await require_found(f"/vendors/{vendor_id}", "Vendor", arg, vendor_id)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List vendors"))
    async def list_vendors(
        search: Annotated[str | None, Field(description="Part of the display name, company name or email.")] = None,
        status: Annotated[Literal["active", "inactive", "all"], Field(description="Which vendors (default active, as the list page).")] = "active",
        card_filter: Annotated[str | None, Field(description="A money-bar card of the Vendors page: unbilled (open purchase "
                                                             "orders), overdue, open_bills, paid (bill payments in the last 30 days).")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Vendors list: display name, company, contact details, address, open balance (unpaid bills) and 1099
        tracking, sorted by display name. Returns one page; `total` counts every match."""
        card = one_of(card_filter, _CARD_FILTERS, "card_filter")
        params = {"is_active": {"active": "true", "inactive": "false"}.get(status), "card_filter": card}
        rows = await store.fetch_rows("/vendors", "vendors", **params)
        return store.paginate(rows, search=search, search_columns=("display_name", "company_name", "email"),
                              select=_LIST_FIELDS, limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get vendor"))
    async def get_vendor(vendor_id: Annotated[int, Field(description="Vendor id.")]) -> dict[str, Any]:
        """One vendor as the vendor page's Vendor details tab shows it: names, contact details, address, notes field,
        ACH details, tax id and 1099 tracking, terms, account no., default expense category, opening balance and the
        open balance. Its transactions and Notes tab have their own tools."""
        return await vendor_or_error(vendor_id)

    @mcp.tool(annotations=read_only("Vendor transactions"))
    async def list_vendor_transactions(
        vendor_id: Annotated[int, Field(description="Vendor id.")],
        txn_type: Annotated[str, Field(description="all, bill, bill_payment, expense, check, purchase_order or vendor_credit.")] = "all",
        date_filter: Annotated[str, Field(description="Relative to the workspace date: last_12_months (the page's default), "
                                                      "this_month, last_month, this_year, last_year, year_to_date, ... or all.")] = "last_12_months",
        date_from: Annotated[str | None, Field(description="Custom range start YYYY-MM-DD (with date_to; overrides date_filter).")] = None,
        date_to: Annotated[str | None, Field(description="Custom range end YYYY-MM-DD.")] = None,
        status: Annotated[Literal["all", "open", "overdue", "paid"], Field(description="open / overdue bills, or paid (bill payments).")] = "all",
        category: Annotated[str | None, Field(description="Part of a category name (transaction or line category).")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Transaction list tab of a vendor page: bills, bill payments, expenses, checks, purchase orders and vendor
        credits with date, number, category, signed total (payments and credits negative) and open balance, newest first."""
        await vendor_or_error(vendor_id)
        kind = one_of(txn_type, _TXN_TYPES, "txn_type")
        start = store.iso_date(date_from, "date_from")
        end = store.iso_date(date_to, "date_to")
        if bool(start) != bool(end):
            raise ToolError("Give both 'date_from' and 'date_to' for a custom range (or neither).")
        params: dict[str, Any] = {"txn_type": kind, "status": status, "category": category}
        if start:
            params.update(date_filter="custom", from_date=start, to_date=end)
        else:
            params["date_filter"] = one_of(date_filter, _DATE_FILTERS, "date_filter")
        data = await store.fetch(f"/vendors/{vendor_id}/transactions", **params) or {}
        page = store.paginate(list(data.get("transactions") or []), limit=limit, offset=offset)
        page["total_amount"] = data.get("total_amount")
        page["overdue_amount"] = data.get("overdue_amount")
        return page

    @mcp.tool(annotations=additive("Create vendor"))
    async def create_vendor(
        display_name: Annotated[str, Field(description="Vendor display name (required, must be unique).")],
        company_name: str | None = None,
        title: str | None = None,
        first_name: str | None = None,
        middle_name: str | None = None,
        last_name: str | None = None,
        suffix: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        mobile_number: str | None = None,
        fax: str | None = None,
        other_phone: str | None = None,
        website: str | None = None,
        name_to_print_on_checks: str | None = None,
        street_address_1: str | None = None,
        street_address_2: str | None = None,
        city: str | None = None,
        state: str | None = None,
        zip_code: str | None = None,
        country: str | None = None,
        notes: str | None = None,
        bank_account_number: Annotated[str | None, Field(description="Bill Pay ACH account number.")] = None,
        routing_number: Annotated[str | None, Field(description="Bill Pay ACH routing number.")] = None,
        ein: Annotated[str | None, Field(description="Business ID no. / SSN.")] = None,
        track_1099: Annotated[bool | None, Field(description="Track payments for 1099.")] = None,
        billing_rate: str | None = None,
        terms: Annotated[str | None, Field(description="A term name (list_payment_terms).")] = None,
        account_no: str | None = None,
        default_expense_category_id: Annotated[int | None, Field(description="Account id of the default expense category (list_accounts).")] = None,
        opening_balance: str | None = None,
        opening_balance_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
    ) -> dict[str, Any]:
        """Add a vendor, as the vendor panel's Save does (Vendors page > New vendor)."""
        name = require_text(display_name, "display_name")
        vendors = await store.fetch_rows("/vendors", "vendors")
        if any(str(v.get("display_name") or "").strip().lower() == name.lower() for v in vendors):
            raise ToolError(f"A vendor named {name!r} already exists; the panel refuses a duplicate display name.")
        if default_expense_category_id:
            await require_found(f"/accounts/{default_expense_category_id}", "Account", "default_expense_category_id",
                                default_expense_category_id)
        body = compact({
            "display_name": name, "company_name": company_name, "email": email, "phone": phone, "title": title,
            "first_name": first_name, "middle_name": middle_name, "last_name": last_name, "suffix": suffix,
            "mobile_number": mobile_number, "fax": fax, "other_phone": other_phone, "website": website,
            "name_to_print_on_checks": name_to_print_on_checks, "street_address_1": street_address_1,
            "street_address_2": street_address_2, "city": city, "state": state, "zip_code": zip_code,
            "country": country, "notes": notes, "bank_account_number": bank_account_number,
            "routing_number": routing_number, "ein": ein, "track_1099": track_1099 or None,
            "billing_rate": billing_rate, "terms": terms, "account_no": account_no,
            "default_expense_category_id": default_expense_category_id or None, "opening_balance": opening_balance,
            "opening_balance_date": store.iso_date(opening_balance_date, "opening_balance_date"),
        })
        created = await client.post("/vendors", {key: value for key, value in body.items() if value != ""})
        return result("created", "Vendor", created, id=(created or {}).get("id"))

    @mcp.tool(annotations=destructive("Update vendor"))
    async def update_vendor(
        vendor_id: Annotated[int, Field(description="Vendor id.")],
        display_name: str | None = None,
        company_name: str | None = None,
        title: str | None = None,
        first_name: str | None = None,
        middle_name: str | None = None,
        last_name: str | None = None,
        suffix: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        mobile_number: str | None = None,
        fax: str | None = None,
        other_phone: str | None = None,
        website: str | None = None,
        name_to_print_on_checks: str | None = None,
        street_address_1: str | None = None,
        street_address_2: str | None = None,
        city: str | None = None,
        state: str | None = None,
        zip_code: str | None = None,
        country: str | None = None,
        notes: str | None = None,
        bank_account_number: str | None = None,
        routing_number: str | None = None,
        ein: str | None = None,
        track_1099: bool | None = None,
        billing_rate: str | None = None,
        terms: str | None = None,
        account_no: str | None = None,
        default_expense_category_id: int | None = None,
        opening_balance: str | None = None,
        opening_balance_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
    ) -> dict[str, Any]:
        """Edit a vendor from the vendor page's Edit panel. Only the fields passed change; "" clears a text field.
        To deactivate use set_vendor_active."""
        await vendor_or_error(vendor_id)
        changes = compact({
            "display_name": display_name, "company_name": company_name, "title": title, "first_name": first_name,
            "middle_name": middle_name, "last_name": last_name, "suffix": suffix, "email": email, "phone": phone,
            "mobile_number": mobile_number, "fax": fax, "other_phone": other_phone, "website": website,
            "name_to_print_on_checks": name_to_print_on_checks, "street_address_1": street_address_1,
            "street_address_2": street_address_2, "city": city, "state": state, "zip_code": zip_code,
            "country": country, "notes": notes, "bank_account_number": bank_account_number,
            "routing_number": routing_number, "ein": ein, "track_1099": track_1099, "billing_rate": billing_rate,
            "terms": terms, "account_no": account_no, "default_expense_category_id": default_expense_category_id,
            "opening_balance": opening_balance,
            "opening_balance_date": store.iso_date(opening_balance_date, "opening_balance_date") if opening_balance_date else opening_balance_date,
        })
        nothing_to_change(changes, "update_vendor")
        if display_name is not None:
            name = require_text(display_name, "display_name")
            others = await store.fetch_rows("/vendors", "vendors")
            if any(v.get("id") != vendor_id and str(v.get("display_name") or "").strip().lower() == name.lower() for v in others):
                raise ToolError(f"Another vendor is already named {name!r}.")
        if default_expense_category_id == 0:
            changes["default_expense_category_id"] = None
        elif default_expense_category_id:
            await require_found(f"/accounts/{default_expense_category_id}", "Account", "default_expense_category_id",
                                default_expense_category_id)
        updated = await client.patch(f"/vendors/{vendor_id}", blank_to_none(changes))
        return result("updated", "Vendor", updated, id=vendor_id)

    @mcp.tool(annotations=destructive("Make vendor active or inactive"))
    async def set_vendor_active(
        vendor_id: Annotated[int, Field(description="Vendor id.")],
        active: Annotated[bool, Field(description="false: 'Make inactive' (kept, not deleted); true: 'Make active'.")],
    ) -> dict[str, Any]:
        """Make a vendor inactive (the vendor page's 'Make inactive' confirmation) or active again."""
        await vendor_or_error(vendor_id)
        updated = await client.patch(f"/vendors/{vendor_id}", {"is_active": active})
        return result("updated", "Vendor", {"id": vendor_id, "display_name": (updated or {}).get("display_name"),
                                            "is_active": (updated or {}).get("is_active")}, id=vendor_id)

    @mcp.tool(annotations=destructive("Merge vendors"))
    async def merge_vendors(
        source_vendor_id: Annotated[int, Field(description="The vendor merged away (made inactive).")],
        target_vendor_id: Annotated[int, Field(description="The vendor that keeps every transaction.")],
    ) -> dict[str, Any]:
        """Merge one vendor into another (vendor page > Merge): every transaction of the source vendor (by vendor id
        or payee name) is moved to the target vendor and the source vendor is made inactive. It cannot be undone."""
        if source_vendor_id == target_vendor_id:
            raise ToolError("'source_vendor_id' and 'target_vendor_id' must be different vendors.")
        await vendor_or_error(source_vendor_id, "source_vendor_id")
        target = await vendor_or_error(target_vendor_id, "target_vendor_id")
        merged = await client.post(f"/vendors/{source_vendor_id}/merge", {"target_vendor_id": target_vendor_id})
        return result("merged", "Vendor", merged, id=source_vendor_id,
                      target={"id": target_vendor_id, "display_name": target.get("display_name")})
