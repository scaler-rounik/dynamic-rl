"""Mileage (vehicles and trips), time activities and customer tasks."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, one_of, read_only, require_found, result
from quickbooks_mcp.tools.customer_tools import customer_or_error

VEHICLE_TYPES = ("Car", "Van", "Truck", "Motorcycle")
PURPOSES = ("business", "personal", "charity", "medical")
PRIORITIES = ("Low", "Medium", "High", "Urgent")
_HHMM = re.compile(r"^\d{1,3}:[0-5]\d$")


async def vehicle_or_error(vehicle_id: int, arg: str = "vehicle_id") -> dict[str, Any]:
    for row in await store.fetch_rows("/mileage/vehicles", "vehicles"):
        if row.get("id") == vehicle_id:
            return row
    raise ToolError(f"Vehicle not found: no vehicle with id {vehicle_id} (argument '{arg}'). Use list_vehicles.")


async def _assignees() -> list[str]:
    """The task panel's 'Assign to' options: the company email and every employee email."""
    company = await store.fetch("/company") or {}
    emails = [company["email"]] if company.get("email") else []
    emails += [row["email"] for row in await store.fetch_rows("/employees", "employees") if row.get("email")]
    return emails


def register(mcp: FastMCP) -> None:
    # ── mileage ──────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List vehicles"))
    async def list_vehicles() -> dict[str, Any]:
        """Vehicles of Mileage > Manage vehicles (primary first): name, year, type, ownership, purchase / service date,
        tax year and miles driven."""
        rows = await store.fetch_rows("/mileage/vehicles", "vehicles")
        return {"total": len(rows), "items": rows}

    @mcp.tool(annotations=read_only("List trips"))
    async def list_trips(
        tax_year: Annotated[int | None, Field(description="Only trips of this year.")] = None,
        date_from: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        date_to: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        purpose: Annotated[str | None, Field(description="business, personal, charity or medical.")] = None,
        status: Annotated[str | None, Field(description="automatic, reviewed or dismissed.")] = None,
        vehicle_id: int | None = None,
        search: Annotated[str | None, Field(description="Part of the start / end point or description.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """Mileage trips, newest first: date, distance, purpose, from / to, description, vehicle, round trip, rate and
        deduction amount."""
        rows = await store.fetch_rows("/mileage", "mileage_entries", tax_year=tax_year,
                                      start_date=store.iso_date(date_from, "date_from"), end_date=store.iso_date(date_to, "date_to"),
                                      purpose=one_of(purpose, PURPOSES, "purpose"), status=status, search=search,
                                      vehicle_id=vehicle_id)
        return store.paginate(rows, limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Mileage summary"))
    async def get_mileage_summary(tax_year: Annotated[int | None, Field(description="Tax year; default the workspace year.")] = None) -> dict[str, Any]:
        """The Mileage overview card for a tax year: total, business and personal miles, trip count, potential deduction,
        unreviewed trips and the standard rate per mile; plus the tax years that have trips."""
        summary = await store.fetch("/mileage/summary", tax_year=tax_year) or {}
        years = await store.fetch("/mileage/tax-years") or {}
        return {**summary, "tax_years": years.get("tax_years")}

    @mcp.tool(annotations=additive("Add vehicle"))
    async def add_vehicle(
        name: Annotated[str, Field(description="Vehicle description (make and model), required.")],
        year: Annotated[str, Field(description="Vehicle year, required.")],
        vehicle_type: Annotated[str, Field(description="Car, Van, Truck or Motorcycle.")] = "Car",
        ownership: Annotated[Literal["Owned", "Leased"], Field(description="Owned or Leased.")] = "Owned",
        purchase_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        service_date: Annotated[str | None, Field(description="Date placed in service YYYY-MM-DD; default the workspace date.")] = None,
        tax_year: Annotated[int | None, Field(description="Tax year; default the workspace year.")] = None,
        make: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Add a vehicle (Mileage > Manage vehicles > Add vehicle > Save). The company's first vehicle becomes primary."""
        if not name.strip():
            raise ToolError("Describe your vehicle (make and model): 'name' is required.")
        if not str(year).strip():
            raise ToolError("Enter the vehicle year: 'year' is required.")
        today = await store.today()
        body = {"name": name.strip(), "year": str(year).strip(), "make": make or None, "model": model or None,
                "vehicle_type": one_of(vehicle_type, VEHICLE_TYPES, "vehicle_type"), "ownership": ownership,
                "purchase_date": store.iso_date(purchase_date, "purchase_date") or today.isoformat(),
                "service_date": store.iso_date(service_date, "service_date") or today.isoformat(),
                "tax_year": tax_year or today.year}
        created = await client.post("/mileage/vehicles", body) or {}
        return result("created", "Vehicle", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update vehicle"))
    async def update_vehicle(
        vehicle_id: Annotated[int, Field(description="Vehicle id.")],
        name: str | None = None,
        year: str | None = None,
        vehicle_type: str | None = None,
        ownership: Literal["Owned", "Leased"] | None = None,
        purchase_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        service_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        tax_year: int | None = None,
        make: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Edit a vehicle (Manage vehicles > vehicle > Save). Only the fields passed change."""
        await vehicle_or_error(vehicle_id)
        changes = compact({"name": name.strip() if name is not None else None, "year": year,
                           "vehicle_type": one_of(vehicle_type, VEHICLE_TYPES, "vehicle_type"), "ownership": ownership,
                           "purchase_date": store.iso_date(purchase_date, "purchase_date"),
                           "service_date": store.iso_date(service_date, "service_date"), "tax_year": tax_year,
                           "make": make, "model": model})
        nothing_to_change(changes, "update_vehicle")
        if name is not None and not name.strip():
            raise ToolError("Argument 'name' cannot be blank.")
        updated = await client.patch(f"/mileage/vehicles/{vehicle_id}", changes)
        return result("updated", "Vehicle", updated, id=vehicle_id)

    @mcp.tool(annotations=additive("Add trip"))
    async def add_trip(
        distance: Annotated[float, Field(description="Distance in miles (> 0).")],
        purpose: Annotated[str, Field(description="business, personal, charity or medical.")] = "business",
        description: Annotated[str | None, Field(description="Business purpose (required for a business trip) or note.")] = None,
        trip_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date.")] = None,
        from_location: Annotated[str | None, Field(description="Start point.")] = None,
        to_location: Annotated[str | None, Field(description="End point.")] = None,
        vehicle_id: int | None = None,
        is_round_trip: bool = False,
    ) -> dict[str, Any]:
        """Log a trip (Mileage > Add trip > Save). The app applies the standard mileage rate of the trip's year and works
        out the deduction amount."""
        kind = one_of(purpose, PURPOSES, "purpose")
        if distance <= 0:
            raise ToolError("Add the distance in miles: 'distance' must be greater than 0.")
        if kind == "business" and not (description or "").strip():
            raise ToolError("Add a business purpose: 'description' is required for a business trip.")
        if vehicle_id is not None:
            await vehicle_or_error(vehicle_id)
        body = {"trip_date": store.iso_date(trip_date, "trip_date") or await store.today_iso(), "distance": float(distance),
                "purpose": kind, "from_location": (from_location or "").strip() or None,
                "to_location": (to_location or "").strip() or None, "description": (description or "").strip() or None,
                "vehicle_id": vehicle_id, "is_round_trip": is_round_trip}
        created = await client.post("/mileage", body) or {}
        return result("created", "Trip", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update trip"))
    async def update_trip(
        trip_id: Annotated[int, Field(description="Trip id (list_trips).")],
        distance: float | None = None,
        purpose: Annotated[str | None, Field(description="business, personal, charity or medical.")] = None,
        description: str | None = None,
        trip_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        from_location: str | None = None,
        to_location: str | None = None,
        vehicle_id: int | None = None,
        is_round_trip: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a trip (trip row > Add trip panel in edit mode > Save). Only the fields passed change."""
        current = await require_found(f"/mileage/{trip_id}", "Trip", "trip_id", trip_id)
        changes = compact({"distance": distance, "purpose": one_of(purpose, PURPOSES, "purpose"), "description": description,
                           "trip_date": store.iso_date(trip_date, "trip_date"), "from_location": from_location,
                           "to_location": to_location, "vehicle_id": vehicle_id, "is_round_trip": is_round_trip})
        nothing_to_change(changes, "update_trip")
        if distance is not None and distance <= 0:
            raise ToolError("'distance' must be greater than 0.")
        if vehicle_id is not None:
            await vehicle_or_error(vehicle_id)
        if (changes.get("purpose") or current.get("purpose")) == "business" and not \
                (changes.get("description") if "description" in changes else current.get("description")):
            raise ToolError("Add a business purpose: a business trip needs a 'description'.")
        changes = {k: (None if v == "" else v) for k, v in changes.items()}
        updated = await client.patch(f"/mileage/{trip_id}", changes)
        return result("updated", "Trip", updated, id=trip_id)

    @mcp.tool(annotations=destructive("Delete trip"))
    async def delete_trip(trip_id: Annotated[int, Field(description="Trip id (list_trips).")]) -> dict[str, Any]:
        """Delete a trip (trip row menu > Delete)."""
        trip = await require_found(f"/mileage/{trip_id}", "Trip", "trip_id", trip_id)
        await client.delete(f"/mileage/{trip_id}")
        return result("deleted", "Trip", {"id": trip_id, "trip_date": trip.get("trip_date"), "distance": trip.get("distance")})

    # ── time ─────────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List time activities"))
    async def list_time_activities(
        customer_id: Annotated[int | None, Field(description="Only time for this customer.")] = None,
        employee_id: int | None = None,
        vendor_id: int | None = None,
        date_from: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        date_to: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """Time activities (Time > timesheet entries): who worked (employee or vendor), customer, service, date, duration
        or start / end time and break, billable, rate and notes."""
        rows = await store.fetch_rows("/timeactivity", "time_activities")
        start, end = store.iso_date(date_from, "date_from"), store.iso_date(date_to, "date_to")

        def keep(row: dict[str, Any]) -> bool:
            day = str(row.get("start_date") or "")[:10]
            return not ((start and day < start) or (end and day > end))

        return store.paginate(rows, filters={"customer_id": customer_id, "employee_id": employee_id, "vendor_id": vendor_id},
                              where=keep, order_by="start_date DESC, id DESC", limit=limit, offset=offset)

    @mcp.tool(annotations=additive("Add time activity"))
    async def create_time_activity(
        name_type: Annotated[Literal["Employee", "Vendor"], Field(description="Who worked: an Employee or a Vendor.")],
        person_id: Annotated[int, Field(description="The employee id or vendor id (per name_type).")],
        start_date: Annotated[str | None, Field(description="Date worked YYYY-MM-DD; default the workspace date.")] = None,
        duration: Annotated[str | None, Field(description="Time worked as HH:MM (when not using start / end times).")] = None,
        start_time: Annotated[str | None, Field(description="Start time, e.g. '09:00 AM' (with end_time instead of duration).")] = None,
        end_time: Annotated[str | None, Field(description="End time, e.g. '05:30 PM'.")] = None,
        break_duration: Annotated[str | None, Field(description="Break as HH:MM (with start / end times).")] = None,
        customer_id: Annotated[int | None, Field(description="Customer worked for (required when billable).")] = None,
        service_id: Annotated[int | None, Field(description="Service item (list_items).")] = None,
        billable: bool = False,
        hourly_rate: Annotated[float | None, Field(description="Billable rate per hour.")] = None,
        taxable: bool = False,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Record time worked (Time > Single time activity > Save)."""
        if name_type == "Employee":
            await require_found(f"/employees/{person_id}", "Employee", "person_id", person_id)
        else:
            await require_found(f"/vendors/{person_id}", "Vendor", "person_id", person_id)
        if customer_id is not None:
            await customer_or_error(customer_id)
        if billable and customer_id is None:
            raise ToolError("Customer is required to make time billable: pass 'customer_id'.")
        if service_id is not None:
            await require_found(f"/items/{service_id}", "Item", "service_id", service_id)
        use_times = start_time is not None or end_time is not None
        if use_times:
            if not (start_time and end_time):
                raise ToolError("Give both 'start_time' and 'end_time' (or a 'duration' instead).")
            if duration:
                raise ToolError("Give either 'duration' or 'start_time' / 'end_time', not both.")
        else:
            if not duration:
                raise ToolError("'duration' (HH:MM) is required when no start / end time is given.")
            if not _HHMM.match(duration.strip()):
                raise ToolError(f"Argument 'duration' must be HH:MM, e.g. '2:30' (got {duration!r}).")
        if break_duration and not _HHMM.match(break_duration.strip()):
            raise ToolError(f"Argument 'break_duration' must be HH:MM (got {break_duration!r}).")
        body = {"name_type": name_type, "employee_id": person_id if name_type == "Employee" else None,
                "vendor_id": person_id if name_type == "Vendor" else None, "customer_id": customer_id,
                "service_id": service_id, "billable": billable,
                "hourly_rate": (float(hourly_rate or 0) if billable else None), "taxable": taxable if billable else False,
                "start_date": store.iso_date(start_date, "start_date") or await store.today_iso(),
                "use_start_end_time": use_times, "duration": None if use_times else duration.strip(),
                "start_time": start_time if use_times else None, "end_time": end_time if use_times else None,
                "break_duration": (break_duration or None) if use_times else None, "notes": notes or None}
        created = await client.post("/timeactivity", body) or {}
        return result("created", "Time activity", created, id=created.get("id"))

    # ── tasks ────────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List tasks"))
    async def list_tasks(customer_id: Annotated[int | None, Field(description="Only this customer's tasks (the customer page's Tasks tab).")] = None) -> dict[str, Any]:
        """Customer tasks: name, description, assignee email, due date, priority and customer."""
        rows = await store.fetch("/tasks", customer_id=customer_id) or []
        return {"total": len(rows), "items": rows}

    async def task_payload(task_name: str, description: str | None, assign_to: str, due_date: str | None,
                           priority: str | None, customer_id: int | None) -> dict[str, Any]:
        if not task_name.strip():
            raise ToolError("Argument 'task_name' is required and cannot be blank.")
        options = await _assignees()
        if assign_to not in options:
            raise ToolError(f"Argument 'assign_to' must be one of the panel's assignees: {', '.join(options) or '(none)'} "
                            f"(got {assign_to!r}).")
        if customer_id is not None:
            await customer_or_error(customer_id)
        return {"task_name": task_name, "description": description or None, "assign_to": assign_to,
                "due_date": due_date, "priority": one_of(priority, PRIORITIES, "priority") if priority else None,
                "customer_id": customer_id}

    @mcp.tool(annotations=additive("Add task"))
    async def create_task(
        task_name: Annotated[str, Field(description="Task name (required).")],
        assign_to: Annotated[str, Field(description="Assignee email: the company email or an employee's email (required).")],
        customer_id: Annotated[int | None, Field(description="Customer the task belongs to.")] = None,
        description: str | None = None,
        due_date: Annotated[str | None, Field(description="YYYY-MM-DD; default the workspace date (stored MM/DD/YYYY, as the panel does).")] = None,
        priority: Annotated[str | None, Field(description="Low, Medium, High or Urgent; omit for none.")] = None,
    ) -> dict[str, Any]:
        """Add a task (customer page > Tasks > Add task > Save)."""
        due = store.iso_date(due_date, "due_date") or await store.today_iso()
        body = await task_payload(task_name, description, assign_to, store.us_date(due), priority, customer_id)
        created = await client.post("/tasks", body) or {}
        return result("created", "Task", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update task"))
    async def update_task(
        task_id: Annotated[int, Field(description="Task id (list_tasks).")],
        task_name: str | None = None,
        description: str | None = None,
        assign_to: Annotated[str | None, Field(description="Assignee email.")] = None,
        due_date: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        priority: Annotated[str | None, Field(description="Low, Medium, High or Urgent; '' clears it.")] = None,
    ) -> dict[str, Any]:
        """Edit a task (task row > Save); like the panel, the whole task is saved with the changes applied."""
        tasks = await store.fetch("/tasks") or []
        current = next((t for t in tasks if t.get("id") == task_id), None)
        if current is None:
            raise ToolError(f"Task not found: no task with id {task_id} (argument 'task_id').")
        changes = compact({"task_name": task_name, "description": description, "assign_to": assign_to,
                           "due_date": due_date, "priority": priority})
        nothing_to_change(changes, "update_task")
        due = store.us_date(store.iso_date(due_date, "due_date")) if due_date else current.get("due_date")
        body = await task_payload(task_name if task_name is not None else current.get("task_name") or "",
                                  description if description is not None else current.get("description"),
                                  assign_to if assign_to is not None else current.get("assign_to") or "",
                                  due, (priority or None) if priority is not None else current.get("priority"),
                                  current.get("customer_id"))
        updated = await client.patch(f"/tasks/{task_id}", body)
        return result("updated", "Task", updated, id=task_id)
