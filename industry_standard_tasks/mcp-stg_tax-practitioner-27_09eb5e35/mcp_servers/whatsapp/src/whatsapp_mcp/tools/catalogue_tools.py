"""Catalogue: products (items) and collections."""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import urlparse

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import compact, require_ids, require_text, ro, rw

_IMPORTER_FIELDS = (
    "importer_name", "importer_address_line1", "importer_address_line2", "importer_city",
    "importer_region", "importer_country", "importer_zip",
)


def _product(p: dict[str, Any]) -> dict[str, Any]:
    out = {
        k: p.get(k)
        for k in (
            "id", "retailer_id", "name", "description", "price", "sale_price", "currency",
            "availability", "condition", "visibility", "category", "brand", "link",
            "country_of_origin", "is_hidden", "created_at",
        )
    }
    out["image_count"] = len(p.get("image_urls") or [])
    if p.get("importer_not_applicable"):
        out["importer_not_applicable"] = True
    for key in _IMPORTER_FIELDS:
        if p.get(key):
            out[key] = p[key]
    return compact(out)


def _link_ok(link: str) -> bool:
    """The backend's own rule for an item link: http(s) scheme and a host."""
    try:
        parsed = urlparse(link)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _check_link(link: str) -> None:
    if not _link_ok(link):
        raise ToolError(
            f"'link' must be a full http:// or https:// URL (got '{link}'); a bare domain is not accepted."
        )


def _price(value: Optional[int], name: str) -> None:
    if value is not None and value < 0:
        raise ToolError(f"'{name}' must be zero or more, in the smallest currency unit.")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("List Catalogue Products"))
    async def list_catalogue_products(
        include_hidden: bool = True, query: Optional[str] = None
    ) -> dict[str, Any]:
        """List the business's catalogue items, newest first.

        Prices are integers in the smallest currency unit (49900 = ₹499.00).
        `include_hidden=false` leaves out hidden items. `query` matches the
        item name or item code (case-insensitive).
        """
        rows = await client.get("/v1/products", include_hidden=include_hidden)
        if query and query.strip():
            needle = query.strip().lower()
            rows = [
                p for p in rows
                if needle in (p.get("name") or "").lower() or needle in (p.get("retailer_id") or "").lower()
            ]
        return {"total": len(rows), "products": [_product(p) for p in rows]}

    @mcp.tool(annotations=ro("Get Catalogue Product"))
    async def get_catalogue_product(product_id: str) -> dict[str, Any]:
        """Get one catalogue item by id with all its fields (image data is summarised as a count)."""
        return _product(await client.get(f"/v1/products/{seg(product_id, 'Product')}"))

    @mcp.tool(annotations=rw("Create Catalogue Product", destructive=False))
    async def create_catalogue_product(
        name: str,
        country_of_origin: str,
        image_urls: list[str],
        price: int = 0,
        sale_price: Optional[int] = None,
        description: Optional[str] = None,
        link: Optional[str] = None,
        item_code: Optional[str] = None,
        currency: str = "INR",
        is_hidden: bool = False,
    ) -> dict[str, Any]:
        """Add a new item to the catalogue.

        `name` (max 200 characters), `country_of_origin` (a country name such
        as 'India') and at least one image are required. `image_urls` takes
        each image as a base64 data URL ('data:image/png;base64,...') or a
        path/URL of an image already stored by the app. `price` and
        `sale_price` are integers in the smallest currency unit (49900 =
        ₹499.00); `sale_price` must be lower than `price`. `link` must be an
        http(s) URL. `item_code` must be unique and is generated when omitted.
        """
        images = [u for u in (image_urls or []) if u and u.strip()]
        if not images:
            raise ToolError("'image_urls' needs at least one image (data URL or stored image path).")
        _price(price, "price")
        _price(sale_price, "sale_price")
        body: dict[str, Any] = {
            "name": require_text(name, "name", max_length=200),
            "price": price,
            "image_urls": images,
            "currency": (currency or "INR").strip().upper(),
            "sale_price": sale_price,
            "description": (description or "").strip() or None,
            "link": (link or "").strip() or None,
            "country_of_origin": require_text(country_of_origin, "country_of_origin", max_length=80),
            "is_hidden": is_hidden,
        }
        if body["link"]:
            _check_link(body["link"])
        if item_code and item_code.strip():
            body["retailer_id"] = item_code.strip()
        return _product(await client.post("/v1/products", body))

    @mcp.tool(annotations=rw("Update Catalogue Product", destructive=True))
    async def update_catalogue_product(
        product_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        price: Optional[int] = None,
        sale_price: Optional[int] = None,
        clear_sale_price: bool = False,
        link: Optional[str] = None,
        country_of_origin: Optional[str] = None,
        category: Optional[str] = None,
        brand: Optional[str] = None,
        item_code: Optional[str] = None,
        is_hidden: Optional[bool] = None,
        importer_not_applicable: Optional[bool] = None,
        importer_name: Optional[str] = None,
        importer_address_line1: Optional[str] = None,
        importer_address_line2: Optional[str] = None,
        importer_city: Optional[str] = None,
        importer_region: Optional[str] = None,
        importer_country: Optional[str] = None,
        importer_zip: Optional[str] = None,
    ) -> dict[str, Any]:
        """Edit an existing catalogue item. Only the arguments you pass change.

        `name` max 200 characters. `price` and `sale_price` are integers in
        the smallest currency unit (49900 = ₹499.00); `sale_price` must stay
        lower than the price — pass `clear_sale_price=true` to remove it.
        `link` must be an http:// or https:// URL ('' clears it), `description`
        '' clears it. As in the app's Edit item form, an item whose saved link
        is not a valid URL cannot be edited until `link` is corrected or
        cleared in the same call (the error says so and suggests the value).
        `country_of_origin` is mandatory on every item: the
        stored one is re-sent, and you must pass it if the item has none.
        `item_code` must be unique. `is_hidden` hides or shows the item.
        Importer details apply only to items whose country of origin is not
        India; they are cleared when the origin is India or
        `importer_not_applicable` is true. Availability, condition and
        visibility cannot be changed in this app.
        """
        current = await client.get(f"/v1/products/{seg(product_id, 'Product')}")
        country = (
            require_text(country_of_origin, "country_of_origin", max_length=80)
            if country_of_origin is not None
            else (current.get("country_of_origin") or "").strip()
        )
        if not country:
            raise ToolError(
                "This item has no country of origin yet; pass 'country_of_origin' (for example 'India')."
            )
        _price(price, "price")
        _price(sale_price, "sale_price")
        new_price = current.get("price") if price is None else price
        if clear_sale_price:
            if sale_price is not None:
                raise ToolError("Pass either 'sale_price' or 'clear_sale_price=true', not both.")
            new_sale = None
        else:
            new_sale = current.get("sale_price") if sale_price is None else sale_price
        if new_sale is not None and new_price is not None and new_sale >= new_price:
            raise ToolError(
                f"Sale price must be less than price (sale {new_sale}, price {new_price}). "
                "Lower 'sale_price' or pass clear_sale_price=true."
            )
        if link is not None:
            new_link = link.strip()
            if new_link:
                _check_link(new_link)
        else:
            # The Edit-item form re-submits the saved link with every edit and keeps its
            # Save button disabled while that link is not a valid URL; the backend rejects
            # it the same way. Say so, instead of passing on a bare "URL is incorrect".
            new_link = (current.get("link") or "").strip()
            if new_link and not _link_ok(new_link):
                fixed = f"https://{new_link}"
                suggestion = f"link='{fixed}'" if _link_ok(fixed) else "a full http:// or https:// URL as 'link'"
                raise ToolError(
                    f"This item's saved link '{new_link}' is not a full http:// or https:// URL, and the "
                    "app does not save any edit to an item while its link is invalid (the Edit item form "
                    f"shows 'URL is incorrect'). Pass {suggestion} to correct it, or link='' to remove "
                    "it, together with your change."
                )
        new_desc = (current.get("description") or "").strip() if description is None else description.strip()

        # Same body the Edit-item form submits (images are unchanged, so not re-sent).
        foreign = country != "India"
        not_applicable = (
            bool(current.get("importer_not_applicable"))
            if importer_not_applicable is None
            else importer_not_applicable
        ) if foreign else False
        importer_active = foreign and not not_applicable
        given = {
            "importer_name": importer_name, "importer_address_line1": importer_address_line1,
            "importer_address_line2": importer_address_line2, "importer_city": importer_city,
            "importer_region": importer_region, "importer_country": importer_country,
            "importer_zip": importer_zip,
        }
        body: dict[str, Any] = {
            "name": (
                require_text(name, "name", max_length=200) if name is not None
                else (current.get("name") or "").strip()
            ),
            "price": new_price or 0,
            "currency": current.get("currency") or "INR",
            "sale_price": new_sale,
            "description": new_desc or None,
            "link": new_link or None,
            "country_of_origin": country,
            "is_hidden": bool(current.get("is_hidden")) if is_hidden is None else is_hidden,
            "importer_not_applicable": not_applicable,
        }
        for key in _IMPORTER_FIELDS:
            value = given[key] if given[key] is not None else (current.get(key) or "")
            body[key] = (value.strip() or None) if importer_active else None
        if category is not None:
            body["category"] = category.strip() or None
        if brand is not None:
            body["brand"] = brand.strip() or None
        code = (item_code if item_code is not None else (current.get("retailer_id") or "")).strip()
        if item_code is not None and not code:
            raise ToolError("'item_code' must not be empty.")
        if code:
            body["retailer_id"] = code
        return _product(await client.patch(f"/v1/products/{seg(product_id, 'Product')}", body))

    @mcp.tool(annotations=rw("Hide or Show Catalogue Product", destructive=True))
    async def set_catalogue_product_hidden(product_id: str, hidden: bool) -> dict[str, Any]:
        """Hide a catalogue item from customers (`hidden=true`) or show it again (`hidden=false`).

        This is the item menu's 'Hide item' / 'Show item' action; nothing else
        about the item changes.
        """
        current = await client.get(f"/v1/products/{seg(product_id, 'Product')}")
        updated = await client.patch(
            f"/v1/products/{seg(product_id, 'Product')}",
            {"is_hidden": hidden, "country_of_origin": current.get("country_of_origin") or "India"},
        )
        return _product(updated)

    @mcp.tool(annotations=rw("Delete Catalogue Product", destructive=True))
    async def delete_catalogue_product(product_id: str) -> dict[str, Any]:
        """Permanently delete a catalogue item; it is also removed from every collection. Cannot be undone."""
        await client.delete(f"/v1/products/{seg(product_id, 'Product')}")
        return {"deleted": True, "product_id": product_id}

    @mcp.tool(annotations=ro("List Catalogue Collections"))
    async def list_catalogue_collections() -> dict[str, Any]:
        """List the catalogue collections (named groups of items) with the product ids in each."""
        rows = await client.get("/v1/collections")
        return {
            "total": len(rows),
            "collections": [
                {k: c.get(k) for k in ("id", "name", "status", "product_ids")} for c in rows
            ],
        }

    @mcp.tool(annotations=rw("Create Catalogue Collection", destructive=False))
    async def create_catalogue_collection(
        name: str, product_ids: Optional[list[str]] = None
    ) -> dict[str, Any]:
        """Create a catalogue collection, optionally with items in it.

        `name` is required, at most 30 characters. `product_ids` are ids from
        list_catalogue_products; unknown ids are rejected.
        """
        collection_name = require_text(name, "name", max_length=30)
        ids = await _known_products(product_ids)
        created = await client.post(
            "/v1/collections", {"name": collection_name, "product_ids": ids}
        )
        return {k: created.get(k) for k in ("id", "name", "status", "product_ids")}

    @mcp.tool(annotations=rw("Update Catalogue Collection", destructive=True))
    async def update_catalogue_collection(
        collection_id: str,
        name: Optional[str] = None,
        product_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Rename a catalogue collection and/or replace the complete set of items in it.

        `name` at most 30 characters. `product_ids`, when passed, becomes the
        full item list (pass [] to empty the collection); include items that
        should stay. Unknown product ids are rejected.
        """
        body: dict[str, Any] = {}
        if name is not None:
            body["name"] = require_text(name, "name", max_length=30)
        if product_ids is not None:
            body["product_ids"] = await _known_products(product_ids)
        if not body:
            raise ToolError("Pass 'name' and/or 'product_ids'.")
        updated = await client.patch(f"/v1/collections/{seg(collection_id, 'Collection')}", body)
        return {k: updated.get(k) for k in ("id", "name", "status", "product_ids")}


async def _known_products(product_ids: Optional[list[str]]) -> list[str]:
    ids = require_ids(product_ids, "product_ids", allow_empty=True)
    if ids:
        known = {p["id"] for p in await client.get("/v1/products")}
        missing = [pid for pid in ids if pid not in known]
        if missing:
            raise ToolError(
                f"Unknown product id(s): {', '.join(missing)}. Use list_catalogue_products for valid ids."
            )
    return ids
