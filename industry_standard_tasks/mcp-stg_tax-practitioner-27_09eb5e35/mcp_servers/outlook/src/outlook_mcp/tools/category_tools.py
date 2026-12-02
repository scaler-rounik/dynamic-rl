"""Category tools: list, create, rename / recolour, favourite, delete (Settings > Accounts >
Categories, and the Categorize menu's 'New category')."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, constants, mailbox
from outlook_mcp.tools._common import additive, mutating, read_only

_NAME_MAX = 255


def category_color(value: str) -> str:
    """A swatch of the category colour picker, by name or hex; the stored value is the swatch's hex."""
    text = (value or "").strip()
    for name, hex_value in constants.CATEGORY_COLORS:
        if text.lower() in (name.lower(), hex_value.lower()):
            return hex_value
    choices = ", ".join(f"{n} ({h})" for n, h in constants.CATEGORY_COLORS)
    raise ToolError(f"'{value}' is not one of the category colours: {choices}.")


def _view(cat: dict[str, Any]) -> dict[str, Any]:
    swatch = next((n for n, h in constants.CATEGORY_COLORS if h.lower() == str(cat.get("color") or "").lower()), None)
    return {
        "category_id": cat["id"], "name": cat["name"], "color": cat.get("color"), "color_name": swatch,
        "is_favorite": bool(cat.get("is_favorite")), "is_system": bool(cat.get("is_system")),
    }


def _check_name(name: str, cats: list[dict[str, Any]], keep_id: int | None = None) -> str:
    trimmed = (name or "").strip()
    if not trimmed:
        raise ToolError("The category name is empty.")
    if len(trimmed) > _NAME_MAX:
        raise ToolError(f"The category name is longer than {_NAME_MAX} characters.")
    return trimmed


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Categories"))
    def list_categories() -> dict[str, Any]:
        """The mailbox's categories (as in Settings > Accounts > Categories): id, name, colour,
        favourite and whether it is a built-in system category (those cannot be deleted)."""
        cats = mailbox.categories()
        return {"categories": [_view(c) for c in cats], "count": len(cats)}

    @mcp.tool(annotations=additive("Create Category"))
    def create_category(name: str, color: str = "Dark red", favorite: bool = False) -> dict[str, Any]:
        """Create a category (New category: name, colour swatch, optional star for Favourites).

        color: a swatch by name or hex - Dark red #AC4F5E (the preselected one), Cranberry #DC626D,
        Dark orange #E9835E, Bronze #CA8057, Peach #FFBA66, Marigold #F2C661, Gold #DAC157, Dark brown
        #946B5C, Lime #A4CC6C, Forest #85B44C, Light green #5EC75A, Dark green #4DA64D, Light teal
        #58D3DB, Dark teal #41A3A3, Steel #4496A9, Sky blue #63D7F7, Dark blue #4178A3, Lavender
        #A79CF1, Dark purple #7E5CA7, Pink #EF85C8, Plum #AD4589, Beige #AFABAA, Mink #9E9B99, Silver
        #B3BFC2, Charcoal #888888, None. Give it to a message afterwards with categorize_message.
        """
        cats = mailbox.categories()
        trimmed = _check_name(name, cats)
        created = client.post("/api/categories", {"name": trimmed, "color": category_color(color), "is_favorite": favorite})
        return {"created": True, **_view(created)}

    @mcp.tool(annotations=mutating("Update Category"))
    def update_category(category: str, new_name: str | None = None, color: str | None = None) -> dict[str, Any]:
        """Rename a category and/or change its colour (the pencil next to it in Settings > Categories).

        category: id or name. color: a swatch name or hex as in create_category.
        """
        if new_name is None and color is None:
            raise ToolError("Give new_name, color or both.")
        cats = mailbox.categories()
        cat = mailbox.resolve_category(category, cats)
        body = {
            "name": _check_name(new_name, cats, int(cat["id"])) if new_name is not None else cat["name"],
            "color": category_color(color) if color is not None else cat.get("color"),
            "is_favorite": bool(cat.get("is_favorite")),
        }
        updated = client.patch(f"/api/categories/{cat['id']}", body)
        return {"updated": True, "old_name": cat["name"], "old_color": cat.get("color"), **_view(updated)}

    @mcp.tool(annotations=mutating("Set Category Favorite"))
    def set_category_favorite(category: str, favorite: bool = True) -> dict[str, Any]:
        """Add a category to Favourites in the folder pane (the star), or remove it with favorite=false."""
        cat = mailbox.resolve_category(category)
        if bool(cat.get("is_favorite")) == favorite:
            return {"changed": False, "note": f"'{cat['name']}' is already {'a' if favorite else 'not a'} favourite.",
                    **_view(cat)}
        updated = client.patch(f"/api/categories/{cat['id']}/toggle-favorite")
        return {"changed": True, **_view(updated)}

    @mcp.tool(annotations=mutating("Delete Category"))
    def delete_category(category: str) -> dict[str, Any]:
        """Delete a category (the bin icon in Settings > Categories); messages lose it. System
        categories cannot be deleted."""
        cat = mailbox.resolve_category(category)
        if cat.get("is_system"):
            raise ToolError(f"'{cat['name']}' is a system category; system categories cannot be deleted.")
        client.delete(f"/api/categories/{cat['id']}")
        return {"deleted": True, "category_id": cat["id"], "name": cat["name"]}
