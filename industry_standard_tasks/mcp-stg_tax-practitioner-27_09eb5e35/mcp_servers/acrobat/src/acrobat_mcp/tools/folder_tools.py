"""Folders in Your Documents."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from acrobat_mcp.client import backend
from acrobat_mcp.tools._common import ToolFailure, folder_paths, read_only, unknown_folder, write


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Folders"))
    async def list_folders(
        parent_id: Annotated[
            str | None,
            Field(
                description="List only the direct children of this folder (a folder id, not a name). "
                "Omit to list every folder at every depth."
            ),
        ] = None,
        root_only: Annotated[
            bool, Field(description="List only top-level folders (ignored when parent_id is given).")
        ] = False,
    ) -> dict[str, Any]:
        """List the folders of Your Documents (sorted by name). Use it to find a folder id or
        to check whether a folder name already exists. Each row has id, name, parent_id, path
        (the folder's path from the top, as the breadcrumb shows it, e.g. 'Clients/Acme'),
        created_at and updated_at; parent_id is null for top-level folders. A parent_id that is
        not one of your folders is an error, not an empty list."""
        client = backend()
        everything = (await client.get("/api/folders", all="1")).get("folders", [])
        paths = folder_paths(everything)
        if parent_id is not None:
            folders = (await client.get("/api/folders", parent_id=parent_id)).get("folders", [])
            if not folders and parent_id not in paths:
                raise ToolFailure(unknown_folder("parent_id", parent_id, everything))
        elif root_only:
            folders = (await client.get("/api/folders")).get("folders", [])
        else:
            folders = everything
        rows = [{**folder, "path": paths.get(str(folder.get("id")))} for folder in folders]
        return {"total": len(rows), "folders": rows}

    @mcp.tool(annotations=write("Create Folder", destructive=False))
    async def create_folder(
        name: Annotated[
            str, Field(min_length=1, max_length=255, description="Folder name. The UI default is 'New Folder'.")
        ] = "New Folder",
        parent_id: Annotated[
            str | None,
            Field(description="Id of an existing folder to nest the new folder in. Omit for top level."),
        ] = None,
    ) -> dict[str, Any]:
        """Create a folder in Your Documents, optionally nested inside another folder.

        The name is required: blank or whitespace-only names are rejected, and names are
        limited to 255 characters. An unknown parent_id returns "Parent folder not found."
        Duplicate names are allowed. Returns the new folder including its id.
        """
        if not name.strip():
            raise ToolFailure("'name' cannot be blank.")
        return await backend().request(
            "POST", "/api/folders", json={"name": name, "parent_id": parent_id}
        )
