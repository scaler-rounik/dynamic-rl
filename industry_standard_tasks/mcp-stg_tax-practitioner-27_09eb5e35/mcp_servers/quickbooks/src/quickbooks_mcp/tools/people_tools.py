"""Team: contractors (with their payments) and employees, as the Team pages and their modals show and save them."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import (
    additive,
    compact,
    destructive,
    nothing_to_change,
    one_of,
    read_only,
    require_found,
    require_text,
    result,
)

_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
GENDERS = ("Female", "Male", "Non-binary", "Prefer not to say")
W9 = ("missing", "ready", "received")


def _check_email(value: str | None, arg: str = "email") -> None:
    if value and value.strip() and not _EMAIL.match(value.strip()):
        raise ToolError(f"Argument '{arg}' is not a valid email address (got {value!r}).")


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def _empty_to_none(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip() or None
    return value


def register(mcp: FastMCP) -> None:
    # ── contractors ──────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List contractors"))
    async def list_contractors(
        search: Annotated[str | None, Field(description="Part of the name or email.")] = None,
        status: Annotated[Literal["active", "inactive", "all"], Field(description="Contractor status filter.")] = "all",
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Team > Contractors list: name, type (Individual / Business), email, status and W-9 status."""
        rows = await store.fetch_rows("/contractors", "contractors")
        return store.paginate(rows, search=search, search_columns=("display_name", "email", "first_name", "last_name"),
                              filters={"status": None if status == "all" else status}, order_by="display_name",
                              limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get contractor"))
    async def get_contractor(
        contractor_id: Annotated[int, Field(description="Contractor id.")],
        include_payments: Annotated[bool, Field(description="Also return the contractor's payments (the page's payments list).")] = True,
    ) -> dict[str, Any]:
        """One contractor's page: personal details (type, names, SSN / EIN, email, address), status, W-9 status and,
        by default, their payments (date, method, status, category, amount) with the total paid."""
        contractor = await require_found(f"/contractors/{contractor_id}", "Contractor", "contractor_id", contractor_id)
        if include_payments:
            data = await store.fetch(f"/contractors/{contractor_id}/payments") or {}
            contractor = {**contractor, "payments": data.get("payments") or [], "payments_total": data.get("total_amount")}
        return contractor

    @mcp.tool(annotations=additive("Add contractor"))
    async def create_contractor(
        display_name: Annotated[str, Field(description="Contractor name (must be unique).")],
        email: Annotated[str | None, Field(description="Email (must be unique when given).")] = None,
    ) -> dict[str, Any]:
        """Add a contractor (Team > Contractors > Add contractor). The app stores status 'active' and W-9 status
        'missing'; fill the W-9 details later with update_contractor."""
        name = require_text(display_name, "display_name")
        _check_email(email)
        body = compact({"display_name": name, "email": (email or "").strip() or None, "status": "active",
                        "w9_status": "missing"})
        created = await client.post("/contractors", body)
        return result("created", "Contractor", created, id=(created or {}).get("id"))

    @mcp.tool(annotations=destructive("Update contractor personal details"))
    async def update_contractor(
        contractor_id: Annotated[int, Field(description="Contractor id.")],
        contractor_type: Annotated[str | None, Field(description="Individual or Business (default: the stored type).")] = None,
        first_name: Annotated[str | None, Field(description="Individual: first name (required for an individual).")] = None,
        last_name: Annotated[str | None, Field(description="Individual: last name.")] = None,
        business_name: Annotated[str | None, Field(description="Business: business name (required for a business).")] = None,
        display_name: str | None = None,
        ssn: Annotated[str | None, Field(description="Individual: SSN, 9 digits.")] = None,
        ein: Annotated[str | None, Field(description="Business: EIN, 9 digits.")] = None,
        email: str | None = None,
        address_line1: Annotated[str | None, Field(description="Street address (required by the panel).")] = None,
        address_city: str | None = None,
        address_state: Annotated[str | None, Field(description="US state, 2-letter code (required by the panel).")] = None,
        address_zip: Annotated[str | None, Field(description="ZIP code, 5 digits.")] = None,
        w9_status: Annotated[str | None, Field(description="missing, ready or received; the panel's Save sets 'ready'.")] = None,
    ) -> dict[str, Any]:
        """Fill in or edit a contractor's W-9 personal details (contractor page > Personal details panel). Fields not
        passed keep their stored value; the panel's rules apply (a first name or business name, an address and a
        state are required; SSN / EIN 9 digits; ZIP 5 digits) and its Save marks the W-9 'ready' unless w9_status
        says otherwise."""
        current = await require_found(f"/contractors/{contractor_id}", "Contractor", "contractor_id", contractor_id)
        kind = one_of(contractor_type, ("Individual", "Business"), "contractor_type") or current.get("contractor_type") or "Individual"
        was_business = current.get("contractor_type") == "Business"
        pick = lambda given, stored: given if given is not None else (stored or "")  # noqa: E731
        stored_first = current.get("first_name")
        if kind == "Individual":
            first = pick(first_name, None if was_business else stored_first)
            last = pick(last_name, None if was_business else current.get("last_name"))
            tax_id = pick(ssn, None if was_business else current.get("ssn"))
            if not first.strip():
                raise ToolError("An Individual contractor needs 'first_name'.")
        else:
            first = pick(business_name, stored_first if was_business else None)
            last = None
            tax_id = pick(ein, current.get("ssn") if was_business else None)
            if not first.strip():
                raise ToolError("A Business contractor needs 'business_name'.")
        if tax_id and len(_digits(tax_id)) != 9:
            raise ToolError(f"Argument '{'ssn' if kind == 'Individual' else 'ein'}' must have 9 digits.")
        new_email = pick(email, current.get("email"))
        _check_email(new_email)
        address = pick(address_line1, current.get("address_line1"))
        state = pick(address_state, current.get("address_state"))
        zip_code = pick(address_zip, current.get("address_zip"))
        if not address.strip():
            raise ToolError("The Personal details panel requires an address: pass 'address_line1'.")
        if not state.strip():
            raise ToolError("The Personal details panel requires a state: pass 'address_state'.")
        if zip_code.strip() and len(_digits(zip_code)) != 5:
            raise ToolError("Argument 'address_zip' must have 5 digits.")
        body: dict[str, Any] = {
            "contractor_type": kind,
            "display_name": _empty_to_none(pick(display_name, current.get("display_name"))),
            "email": _empty_to_none(new_email),
            "address_line1": _empty_to_none(address),
            "address_city": _empty_to_none(pick(address_city, current.get("address_city"))),
            "address_state": _empty_to_none(state),
            "address_zip": _empty_to_none(zip_code),
            "w9_status": one_of(w9_status, W9, "w9_status") or "ready",
            "first_name": _empty_to_none(first),
            "ssn": _empty_to_none(tax_id),
        }
        body = {key: value for key, value in body.items() if value is not None}
        if kind == "Individual":
            if _empty_to_none(last) is not None:
                body["last_name"] = _empty_to_none(last)
        else:
            body["last_name"] = None
        updated = await client.patch(f"/contractors/{contractor_id}", body)
        return result("updated", "Contractor", updated, id=contractor_id)

    # ── employees ────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List employees"))
    async def list_employees(
        search: Annotated[str | None, Field(description="Part of the name or email.")] = None,
        status: Annotated[Literal["active", "inactive", "all"], Field(description="Employee status filter.")] = "all",
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Team > Employees list: name, email, phone, status, hire date, job title and department."""
        rows = await store.fetch_rows("/employees", "employees")
        fields = ("id", "display_name", "first_name", "middle_name", "last_name", "email", "phone", "status",
                  "hire_date", "termination_date", "job_title", "department", "manager")
        return store.paginate(rows, search=search, search_columns=("display_name", "email", "first_name", "last_name"),
                              filters={"status": None if status == "all" else status}, order_by="display_name",
                              select=fields, limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get employee"))
    async def get_employee(employee_id: Annotated[int, Field(description="Employee id.")]) -> dict[str, Any]:
        """One employee's page: personal info (names, phones, home and mailing address, birth date, gender, SSN),
        employment details (status, hire / termination date, manager, department, job title, employee ID, name on
        checks, billing rate, billable by default) and the Notes field."""
        return await require_found(f"/employees/{employee_id}", "Employee", "employee_id", employee_id)

    @mcp.tool(annotations=additive("Add employee"))
    async def create_employee(
        first_name: Annotated[str, Field(description="First name (required).")],
        last_name: Annotated[str, Field(description="Last name (required).")],
        middle_name: Annotated[str | None, Field(description="Middle name or initial.")] = None,
        email: str | None = None,
        hire_date: Annotated[str | None, Field(description="Hire date YYYY-MM-DD.")] = None,
    ) -> dict[str, Any]:
        """Add an employee (Team > Employees > Add employee). The display name is 'First [Middle] Last' and the status
        'active', as the modal saves them."""
        first = require_text(first_name, "first_name")
        last = require_text(last_name, "last_name")
        _check_email(email)
        middle = (middle_name or "").strip()
        body = compact({
            "display_name": f"{first} {middle} {last}" if middle else f"{first} {last}",
            "first_name": first, "middle_name": middle or None, "last_name": last,
            "email": (email or "").strip() or None, "hire_date": store.iso_date(hire_date, "hire_date"),
            "status": "active",
        })
        created = await client.post("/employees", body)
        return result("created", "Employee", created, id=(created or {}).get("id"))

    @mcp.tool(annotations=destructive("Update employee personal info"))
    async def update_employee_personal_info(
        employee_id: Annotated[int, Field(description="Employee id.")],
        first_name: str | None = None,
        middle_name: str | None = None,
        last_name: str | None = None,
        preferred_first_name: str | None = None,
        title: str | None = None,
        email: str | None = None,
        home_phone: str | None = None,
        work_phone: str | None = None,
        mobile_phone: str | None = None,
        address: Annotated[str | None, Field(description="Home street address.")] = None,
        city: str | None = None,
        state: str | None = None,
        zip_code: str | None = None,
        mailing_address_same: Annotated[bool | None, Field(description="Mailing address is the home address.")] = None,
        mailing_address: str | None = None,
        mailing_city: str | None = None,
        mailing_state: str | None = None,
        mailing_zip: str | None = None,
        birth_date: Annotated[str | None, Field(description="Birth date YYYY-MM-DD (in the past, at least 14 years before the workspace date).")] = None,
        gender: Annotated[str | None, Field(description="Female, Male, Non-binary or Prefer not to say.")] = None,
        ssn: Annotated[str | None, Field(description="SSN, 9 digits.")] = None,
    ) -> dict[str, Any]:
        """Edit an employee's personal info (employee page > Personal info). Fields not passed keep their stored
        value and "" clears one. Like the modal's Save, the whole personal section is saved: the display name is
        rebuilt (preferred first name, else first middle last) and the main phone is mobile, else home, else work."""
        current = await require_found(f"/employees/{employee_id}", "Employee", "employee_id", employee_id)
        given = compact({
            "first_name": first_name, "middle_name": middle_name, "last_name": last_name,
            "preferred_first_name": preferred_first_name, "title": title, "email": email, "home_phone": home_phone,
            "work_phone": work_phone, "mobile_phone": mobile_phone, "address": address, "city": city, "state": state,
            "zip_code": zip_code, "mailing_address_same": mailing_address_same, "mailing_address": mailing_address,
            "mailing_city": mailing_city, "mailing_state": mailing_state, "mailing_zip": mailing_zip,
            "birth_date": birth_date, "gender": gender, "ssn": ssn,
        })
        nothing_to_change(given, "update_employee_personal_info")
        _check_email(email)
        if gender:
            given["gender"] = one_of(gender, GENDERS, "gender")
        if ssn:
            if len(_digits(ssn)) != 9:
                raise ToolError("Argument 'ssn' must have 9 digits.")
            given["ssn"] = _digits(ssn)
        if birth_date:
            born = date.fromisoformat(store.iso_date(birth_date, "birth_date") or "")
            today = await store.today()
            if born > today:
                raise ToolError("Argument 'birth_date' must be in the past.")
            age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
            if age < 14:
                raise ToolError("Employee must be at least 14 years old (argument 'birth_date').")
            given["birth_date"] = store.us_date(born.isoformat())
        merged = {**current, **given}
        text = lambda key: _empty_to_none(merged.get(key))  # noqa: E731
        preferred = text("preferred_first_name")
        parts = [text("first_name"), text("middle_name"), text("last_name")]
        display = preferred or (" ".join(p for p in parts if p) or None)
        body = {
            "first_name": text("first_name"), "middle_name": text("middle_name"), "last_name": text("last_name"),
            "display_name": display, "email": text("email"),
            "phone": text("mobile_phone") or text("home_phone") or text("work_phone"),
            "preferred_first_name": preferred, "title": text("title"), "home_phone": text("home_phone"),
            "work_phone": text("work_phone"), "mobile_phone": text("mobile_phone"), "address": text("address"),
            "city": text("city"), "state": text("state"), "zip_code": text("zip_code"),
            "mailing_address_same": bool(merged.get("mailing_address_same", True)),
            "mailing_address": text("mailing_address"), "mailing_city": text("mailing_city"),
            "mailing_state": text("mailing_state"), "mailing_zip": text("mailing_zip"),
            "birth_date": text("birth_date"), "gender": text("gender"), "ssn": text("ssn"),
        }
        if not body["display_name"]:
            raise ToolError("The employee needs a name: first, last or preferred first name cannot all be empty.")
        updated = await client.patch(f"/employees/{employee_id}", body)
        return result("updated", "Employee", updated, id=employee_id)

    @mcp.tool(annotations=destructive("Update employee employment details"))
    async def update_employee_employment_details(
        employee_id: Annotated[int, Field(description="Employee id.")],
        status: Annotated[str | None, Field(description="active or inactive.")] = None,
        hire_date: Annotated[str | None, Field(description="Hire date YYYY-MM-DD.")] = None,
        termination_date: Annotated[str | None, Field(description="Termination date YYYY-MM-DD (only kept while inactive).")] = None,
        manager: Annotated[str | None, Field(description="Manager: another employee's display name.")] = None,
        department: str | None = None,
        job_title: str | None = None,
        employee_id_number: str | None = None,
        name_to_print_on_checks: str | None = None,
        billing_rate: Annotated[float | None, Field(description="Billing rate per hour.")] = None,
        billable_by_default: bool | None = None,
    ) -> dict[str, Any]:
        """Edit an employee's employment details (employee page > Employment details). Fields not passed keep their
        stored value; like the modal's Save, the whole section is saved (dates as the modal's date picker writes them,
        MM/DD/YYYY; the name on checks defaults to the legal name; the termination date only while inactive)."""
        current = await require_found(f"/employees/{employee_id}", "Employee", "employee_id", employee_id)
        given = compact({"status": status, "hire_date": hire_date, "termination_date": termination_date,
                         "manager": manager, "department": department, "job_title": job_title,
                         "employee_id_number": employee_id_number, "name_to_print_on_checks": name_to_print_on_checks,
                         "billing_rate": billing_rate, "billable_by_default": billable_by_default})
        nothing_to_change(given, "update_employee_employment_details")
        new_status = one_of(status, ("active", "inactive"), "status") or current.get("status") or "active"

        def picked_date(value: str | None, arg: str, stored: Any) -> str | None:
            if value is not None:
                iso = store.iso_date(value, arg)
                return store.us_date(iso) if iso else None
            parsed = store.as_date(stored)
            return store.us_date(parsed.isoformat()) if parsed else (stored or None)

        if manager:
            names = {row.get("display_name") for row in await store.fetch_rows("/employees", "employees")
                     if row.get("id") != employee_id}
            if manager not in names:
                raise ToolError(f"Argument 'manager' must be another employee's display name (got {manager!r}).")
        legal = " ".join(p for p in (current.get("first_name"), current.get("middle_name"), current.get("last_name")) if p) \
            or current.get("display_name") or ""
        merged = {**current, **given}
        body = {
            "status": new_status,
            "hire_date": picked_date(hire_date, "hire_date", current.get("hire_date")),
            "termination_date": (picked_date(termination_date, "termination_date", current.get("termination_date"))
                                 if new_status == "inactive" else None),
            "manager": _empty_to_none(merged.get("manager")),
            "department": _empty_to_none(merged.get("department")),
            "job_title": _empty_to_none(merged.get("job_title")),
            "employee_id_number": _empty_to_none(merged.get("employee_id_number")),
            "name_to_print_on_checks": _empty_to_none(merged.get("name_to_print_on_checks")) or legal or None,
            "billing_rate": merged.get("billing_rate") if merged.get("billing_rate") is not None else 0,
            "billable_by_default": bool(merged.get("billable_by_default")),
        }
        if termination_date and new_status != "inactive":
            raise ToolError("A termination date is only kept for an inactive employee: pass status='inactive' too.")
        updated = await client.patch(f"/employees/{employee_id}", body)
        return result("updated", "Employee", updated, id=employee_id)

    @mcp.tool(annotations=destructive("Update employee notes"))
    async def update_employee_notes(
        employee_id: Annotated[int, Field(description="Employee id.")],
        notes: Annotated[str, Field(description="The full notes text (replaces the stored notes; '' clears them).")],
    ) -> dict[str, Any]:
        """Write the free-form notes of an employee (employee page > Notes drawer > Save)."""
        await require_found(f"/employees/{employee_id}", "Employee", "employee_id", employee_id)
        updated = await client.patch(f"/employees/{employee_id}", {"notes": notes.strip() or None})
        return result("updated", "Employee", {"id": employee_id, "notes": (updated or {}).get("notes")}, id=employee_id)
