"""Products and services (items) and product categories."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, one_of, read_only, require_found, result

ITEM_TYPES = ("Service", "Inventory", "Non-inventory", "Bundle")
DEFAULT_INCOME_ACCOUNT = {"Inventory": "Sales of Product Income", "Non-inventory": "Services", "Service": "Services",
                          "Bundle": "Sales of Product Income"}


async def item_or_error(item_id: int, arg: str = "item_id") -> dict[str, Any]:
    return await require_found(f"/items/{item_id}", "Item", arg, item_id)


async def _account_name(account_id: int | None, arg: str) -> str | None:
    if account_id is None:
        return None
    account = await require_found(f"/accounts/{account_id}", "Account", arg, account_id)
    return account.get("name")


async def _category_name(name: str | None) -> str | None:
    """A category named on an item must exist (the drawer's Category field picks one)."""
    if not name:
        return name
    rows = await store.fetch_rows("/categories", "categories")
    for row in rows:
        if str(row.get("name") or "").strip().lower() == name.strip().lower():
            return row.get("name")
    offered = ", ".join(repr(r.get("name")) for r in rows) or "none yet (create_category adds one)"
    raise ToolError(f"No product category named {name!r}; the categories are: {offered}.")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List products and services"))
    async def list_items(
        search: Annotated[str | None, Field(description="Part of the name, SKU or description.")] = None,
        item_type: Annotated[str | None, Field(description="Service, Inventory, Non-inventory or Bundle.")] = None,
        category: Annotated[str | None, Field(description="Only items of this category.")] = None,
        status: Annotated[Literal["active", "inactive", "all"], Field(description="Active (default), inactive or all.")] = "active",
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 100,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """The Products and services list: name, SKU, type, description, sales price, cost, income / expense / asset
        account, quantity on hand, reorder point, category, taxable and active flags."""
        rows = await store.fetch_rows("/items", "items", item_type=one_of(item_type, ITEM_TYPES, "item_type"),
                                      is_active={"active": "true", "inactive": "false"}.get(status))
        return store.paginate(rows, search=search, search_columns=("name", "sku", "description"),
                              filters={"category": category}, order_by="name", limit=limit, offset=offset)

    @mcp.tool(annotations=read_only("Get product or service"))
    async def get_item(item_id: Annotated[int, Field(description="Item id.")]) -> dict[str, Any]:
        """One product / service with every field of its edit drawer."""
        return await item_or_error(item_id)

    @mcp.tool(annotations=additive("Create product or service"))
    async def create_item(
        name: Annotated[str, Field(description="Name (required).")],
        item_type: Annotated[str, Field(description="Service, Inventory, Non-inventory or Bundle.")],
        sku: str | None = None,
        description: Annotated[str | None, Field(description="Sales description.")] = None,
        sales_price: float | None = None,
        cost: float | None = None,
        purchase_description: str | None = None,
        income_account_id: Annotated[int | None, Field(description="Income account (list_accounts); default the type's usual "
                                                                   "income account (Services / Sales of Product Income) when it exists.")] = None,
        expense_account_id: Annotated[int | None, Field(description="Expense account.")] = None,
        asset_account_id: Annotated[int | None, Field(description="Inventory asset account (Inventory only).")] = None,
        qty_on_hand: Annotated[float | None, Field(description="Initial quantity on hand (Inventory; required for Inventory).")] = None,
        reorder_point: Annotated[float | None, Field(description="Reorder point (Inventory).")] = None,
        category: Annotated[str | None, Field(description="Product category name (list_categories).")] = None,
    ) -> dict[str, Any]:
        """Add a product or service (Products and services > New > Save and close). It is saved active and taxable, as the
        drawer saves it."""
        text = name.strip()
        if not text:
            raise ToolError("Argument 'name' is required and cannot be blank.")
        kind = one_of(item_type, ITEM_TYPES, "item_type")
        if kind == "Inventory" and qty_on_hand is None:
            raise ToolError("An Inventory item needs 'qty_on_hand' (the drawer requires an initial quantity).")
        inventory = kind == "Inventory"
        body = compact({
            "name": text, "item_type": kind, "sku": sku or None, "description": description or None,
            "purchase_description": purchase_description or None, "sales_price": sales_price, "cost": cost,
            "qty_on_hand": qty_on_hand if inventory else None, "reorder_point": reorder_point if inventory else None,
            "category": await _category_name(category), "taxable": True,
            "income_account_name": await _account_name(income_account_id, "income_account_id") or DEFAULT_INCOME_ACCOUNT[kind],
            "expense_account_name": await _account_name(expense_account_id, "expense_account_id"),
            "asset_account_name": await _account_name(asset_account_id, "asset_account_id") if inventory else None,
        })
        for key, account_id in (("income_account_id", income_account_id), ("expense_account_id", expense_account_id),
                                ("asset_account_id", asset_account_id if inventory else None)):
            if account_id is not None:
                body[key] = account_id
        created = await client.post("/items", body) or {}
        return result("created", "Item", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update product or service"))
    async def update_item(
        item_id: Annotated[int, Field(description="Item id.")],
        name: str | None = None,
        item_type: Annotated[str | None, Field(description="Service, Inventory, Non-inventory or Bundle.")] = None,
        sku: str | None = None,
        description: str | None = None,
        sales_price: float | None = None,
        cost: float | None = None,
        purchase_description: str | None = None,
        income_account_id: int | None = None,
        expense_account_id: int | None = None,
        asset_account_id: int | None = None,
        qty_on_hand: float | None = None,
        reorder_point: float | None = None,
        category: Annotated[str | None, Field(description="Category name; '' removes the category.")] = None,
        taxable: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a product or service (its edit drawer > Save). Only the fields passed change; "" clears a text field."""
        await item_or_error(item_id)
        changes = compact({"name": name, "item_type": one_of(item_type, ITEM_TYPES, "item_type"), "sku": sku,
                           "description": description, "sales_price": sales_price, "cost": cost,
                           "purchase_description": purchase_description, "qty_on_hand": qty_on_hand,
                           "reorder_point": reorder_point, "taxable": taxable})
        if category is not None:
            changes["category"] = await _category_name(category) if category else None
        for key, account_id in (("income_account", income_account_id), ("expense_account", expense_account_id),
                                ("asset_account", asset_account_id)):
            if account_id is not None:
                changes[f"{key}_id"] = account_id
                changes[f"{key}_name"] = await _account_name(account_id, f"{key}_id")
        nothing_to_change(changes, "update_item")
        if name is not None and not name.strip():
            raise ToolError("Argument 'name' cannot be blank.")
        changes = {key: (None if value == "" else value) for key, value in changes.items()}
        updated = await client.patch(f"/items/{item_id}", changes)
        return result("updated", "Item", updated, id=item_id)

    @mcp.tool(annotations=destructive("Assign category to products"))
    async def set_items_category(
        item_ids: Annotated[list[int], Field(description="Items to change (one or several, as the batch action bar).")],
        category: Annotated[str, Field(description="Category name (list_categories).")],
    ) -> dict[str, Any]:
        """Assign one category to several products / services (select rows > Assign category)."""
        name = await _category_name(category)
        ids = list(dict.fromkeys(item_ids))
        if not ids:
            raise ToolError("'item_ids' must not be empty.")
        for item_id in ids:
            await item_or_error(item_id, "item_ids")
        done = [await client.patch(f"/items/{item_id}", {"category": name}) for item_id in ids]
        return result("updated", "Items", [{"id": d.get("id"), "name": d.get("name"), "category": d.get("category")} for d in done])

    @mcp.tool(annotations=destructive("Make products active or inactive"))
    async def set_items_active(
        item_ids: Annotated[list[int], Field(description="Items to change (one or several).")],
        active: Annotated[bool, Field(description="false: Make inactive (kept, hidden from the forms); true: Make active.")],
    ) -> dict[str, Any]:
        """Make products / services inactive (select rows > Make inactive > confirm) or active again."""
        ids = list(dict.fromkeys(item_ids))
        if not ids:
            raise ToolError("'item_ids' must not be empty.")
        for item_id in ids:
            await item_or_error(item_id, "item_ids")
        done = [await client.patch(f"/items/{item_id}", {"is_active": active}) for item_id in ids]
        return result("updated", "Items", [{"id": d.get("id"), "name": d.get("name"), "is_active": d.get("is_active")} for d in done])

    # ── categories ───────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List product categories"))
    async def list_categories() -> dict[str, Any]:
        """Product categories (Products and services > Manage categories) as a tree: name, parent, depth and how many
        items each holds."""
        rows = await store.fetch_rows("/categories", "categories")
        return {"total": len(rows), "items": rows}

    async def category_or_error(category_id: int) -> dict[str, Any]:
        for row in await store.fetch_rows("/categories", "categories"):
            if row.get("id") == category_id:
                return row
        raise ToolError(f"Category not found: no category with id {category_id} (argument 'category_id').")

    @mcp.tool(annotations=additive("Create product category"))
    async def create_category(
        name: Annotated[str, Field(description="Category name (unique).")],
        parent_id: Annotated[int | None, Field(description="Parent category id: makes it a sub-category.")] = None,
    ) -> dict[str, Any]:
        """Add a product category or sub-category (Manage categories > New category > Save)."""
        if parent_id is not None:
            await category_or_error(parent_id)
        created = await client.post("/categories", compact({"name": name.strip(), "parent_id": parent_id})) or {}
        return result("created", "Category", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update product category"))
    async def update_category(
        category_id: Annotated[int, Field(description="Category id.")],
        name: str | None = None,
        parent_id: Annotated[int | None, Field(description="New parent category id; 0 makes it a top-level category.")] = None,
    ) -> dict[str, Any]:
        """Rename a product category or move it under another one. Items of the category follow a rename."""
        await category_or_error(category_id)
        changes: dict[str, Any] = compact({"name": name.strip() if name is not None else None})
        if parent_id is not None:
            changes["parent_id"] = None if parent_id == 0 else parent_id
        nothing_to_change(changes, "update_category")
        updated = await client.patch(f"/categories/{category_id}", changes)
        return result("updated", "Category", updated, id=category_id)

    @mcp.tool(annotations=destructive("Delete product category"))
    async def delete_category(category_id: Annotated[int, Field(description="Category id.")]) -> dict[str, Any]:
        """Remove a product category: its sub-categories move to the top level and its items lose the category."""
        row = await category_or_error(category_id)
        done = await client.delete(f"/categories/{category_id}")
        return result("deleted", "Category", {"id": category_id, "name": row.get("name")}, backend=done)
