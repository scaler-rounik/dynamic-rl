"""Folder tools: create, rename, move, delete, favourite, colour, empty, mark all as read.

The folder pane's context menu: system folders (Inbox, Sent Items ...) cannot be renamed,
moved or deleted; a folder's colour and favourite state can be changed for any folder.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, constants
from outlook_mcp.mailbox import Folders
from outlook_mcp.tools._common import additive, mutating

_NAME_MAX = 256  # the folder pane's limit ("Folder name is too long"); the backend allows 255


def _folder_state(folder_id: int) -> dict[str, Any]:
    folders = Folders()
    folder = folders.by_id.get(int(folder_id))
    if folder is None:
        return {"folder_id": folder_id, "exists": False}
    return {
        "folder_id": folder["id"], "name": folder["name"], "slug": folder["slug"], "path": folders.path(folder),
        "folder_type": folder["folder_type"], "parent_id": folder.get("parent_id"),
        "is_favorite": bool(folder.get("is_favorite")), "color": folder.get("color"),
        "total_count": folder.get("total_count"), "unread_count": folder.get("unread_count"),
    }


def _locked(folders: Folders, folder: dict[str, Any], action: str) -> None:
    if folders.is_top_system(folder):
        raise ToolError(f"{folder['name']} is a system folder; system folders cannot be {action}.")


def _check_name(name: str) -> str:
    trimmed = (name or "").strip()
    if not trimmed:
        raise ToolError("The folder name is empty.")
    if len(trimmed) > _NAME_MAX:
        raise ToolError(f"Folder name is too long (at most {_NAME_MAX} characters).")
    return trimmed


def folder_color(value: str | None) -> str:
    """A colour of the folder menu's swatch grid, by name or hex; '' for "Automatic" (no colour)."""
    if value is None or str(value).strip().lower() in ("", "automatic", "none", "no color", "no colour", "default"):
        return ""
    text = str(value).strip()
    for name, hex_value in constants.FOLDER_COLORS:
        if text.lower() in (name.lower(), hex_value.lower()):
            return hex_value
    # A category-palette name whose colour is also one of the folder swatches (Marigold = Yellow ...).
    for name, hex_value in constants.CATEGORY_COLORS:
        if text.lower() == name.lower():
            match = [h for _, h in constants.FOLDER_COLORS if h.lower() == hex_value.lower()]
            if match:
                return match[0]
    choices = ", ".join(f"{n} ({h})" for n, h in constants.FOLDER_COLORS)
    raise ToolError(f"'{value}' is not one of the folder colours the menu offers: {choices}, or Automatic (no colour).")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=additive("Create Folder"))
    def create_folder(name: str, parent_folder: str | None = None) -> dict[str, Any]:
        """Create a mail folder ('New folder' at the bottom of the pane), or a subfolder of an
        existing folder ('Create new subfolder' on that folder).

        Args:
            name: the new folder's name.
            parent_folder: id, name or path of the folder to create it in; leave out for a top-level folder.
        """
        trimmed = _check_name(name)
        body: dict[str, Any] = {"name": trimmed}
        if parent_folder is not None:
            parent = Folders().resolve(parent_folder, "parent_folder")
            body["parent_id"] = parent["id"]
        created = client.post("/api/folders", body)
        return {"created": True, **_folder_state(int(created["id"]))}

    @mcp.tool(annotations=mutating("Rename Folder"))
    def rename_folder(folder: str, new_name: str) -> dict[str, Any]:
        """Rename one of your folders (Rename in the folder's menu). System folders cannot be renamed."""
        folders = Folders()
        target = folders.resolve(folder)
        _locked(folders, target, "renamed")
        trimmed = _check_name(new_name)
        client.patch(f"/api/folders/{target['id']}", {"name": trimmed})
        return {"renamed": True, "old_name": target["name"], **_folder_state(int(target["id"]))}

    @mcp.tool(annotations=mutating("Move Folder"))
    def move_folder(folder: str, new_parent_folder: str) -> dict[str, Any]:
        """Move one of your folders into another folder (Move > choose the destination > Move).

        The destination can be any folder except Drafts and the folder itself or one of its own
        subfolders. System folders cannot be moved.
        """
        folders = Folders()
        target = folders.resolve(folder)
        _locked(folders, target, "moved")
        parent = folders.resolve(new_parent_folder, "new_parent_folder")
        if parent["slug"] == "drafts":
            raise ToolError("Drafts cannot hold folders; choose another destination.")
        node: dict[str, Any] | None = parent
        while node is not None:
            if int(node["id"]) == int(target["id"]):
                raise ToolError("A folder cannot be moved into itself or into one of its own subfolders.")
            pid = node.get("parent_id")
            node = folders.by_id.get(int(pid)) if pid is not None else None
        if target.get("parent_id") == parent["id"]:
            return {"moved": False, "note": f"{target['name']} is already in {folders.path(parent)}.",
                    **_folder_state(int(target["id"]))}
        client.patch(f"/api/folders/{target['id']}", {"parent_id": parent["id"]})
        return {"moved": True, **_folder_state(int(target["id"]))}

    @mcp.tool(annotations=mutating("Delete Folder"))
    def delete_folder(folder: str) -> dict[str, Any]:
        """Delete one of your folders (Delete, confirmed). Its messages, and those of its subfolders,
        move to Deleted Items; the subfolders are deleted with it. System folders cannot be deleted."""
        folders = Folders()
        target = folders.resolve(folder)
        _locked(folders, target, "deleted")
        out = client.delete(f"/api/folders/{target['id']}")
        return {"deleted": True, "folder_id": target["id"], "path": folders.path(target),
                "messages_moved_to_deleted_items": (out or {}).get("messages_moved_to_trash")}

    @mcp.tool(annotations=mutating("Set Folder Favorite"))
    def set_folder_favorite(folder: str, favorite: bool = True) -> dict[str, Any]:
        """Add a folder to Favourites at the top of the folder pane, or remove it with favorite=false."""
        folders = Folders()
        target = folders.resolve(folder)
        if bool(target.get("is_favorite")) == favorite:
            return {"changed": False, "note": f"{target['name']} is already {'in' if favorite else 'not in'} Favourites.",
                    **_folder_state(int(target["id"]))}
        client.patch(f"/api/folders/{target['id']}/toggle-favorite")
        return {"changed": True, **_folder_state(int(target["id"]))}

    @mcp.tool(annotations=mutating("Set Folder Color"))
    def set_folder_color(folder: str, color: str) -> dict[str, Any]:
        """Change a folder's colour (Change colour > swatch), or 'Automatic' for no colour.

        color: a swatch of the menu by name or hex - Red #D06B64, Orange #F5A45D, Yellow #F2C661,
        Brown #CA8057, Lime #A4CC6C, Green #4DA64D, Teal #58D3DB, Dark teal #41A3A3, Light blue #7DB8E8,
        Dark blue #4178A3, Lavender #A79CF1, Purple #7E5CA7, Pink #EF85C8, Magenta #AD4589,
        Gray #B3BFC2 - or Automatic.
        """
        target = Folders().resolve(folder)
        value = folder_color(color)
        client.patch(f"/api/folders/{target['id']}", {"color": value})
        return {"changed": True, **_folder_state(int(target["id"]))}

    @mcp.tool(annotations=mutating("Empty Folder"))
    def empty_folder(folder: str) -> dict[str, Any]:
        """Empty a folder ('Empty folder', confirmed with 'Delete all').

        In Deleted Items every message is deleted for good (with its attachments). In any other
        folder the messages move to Deleted Items. The folder itself stays.
        """
        folders = Folders()
        target = folders.resolve(folder)
        if not target.get("total_count"):
            raise ToolError(f"{folders.path(target)} is already empty ('Empty folder' is not offered for an empty folder).")
        out = client.post(f"/api/folders/{target['id']}/empty")
        return {
            "emptied": True,
            "folder": folders.ref(int(target["id"])),
            "messages_affected": out.get("affected_count"),
            "deleted_for_good": bool(out.get("permanently_deleted")),
        }

    @mcp.tool(annotations=mutating("Mark All As Read"))
    def mark_all_as_read(folder: str) -> dict[str, Any]:
        """Mark every unread message of a folder as read ('Mark all as read' on the folder)."""
        folders = Folders()
        target = folders.resolve(folder)
        if not target.get("unread_count"):
            return {"changed": False, "note": f"{folders.path(target)} has no unread message.",
                    **_folder_state(int(target["id"]))}
        out = client.patch(f"/api/folders/{target['id']}/mark-all-read")
        return {"marked_read": out.get("marked_count"), **_folder_state(int(target["id"]))}
