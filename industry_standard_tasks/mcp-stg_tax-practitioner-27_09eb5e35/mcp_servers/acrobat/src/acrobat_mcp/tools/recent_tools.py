"""Recent / Starred / Shared lists: star, unstar, remove, clear, unshare, remove link."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from acrobat_mcp.client import BackendError, backend
from acrobat_mcp.tools._common import (
    DEFAULT_PAGE_ROWS,
    MAX_PAGE_ROWS,
    ToolFailure,
    contains,
    dense,
    nothing_contains,
    paged,
    path_id,
    read_only,
    write,
)

ItemId = Annotated[
    str,
    Field(description="Recent item id from list_recent_items (for files it equals the file id)."),
]


async def _recent_file_item(item_id: str) -> dict[str, Any]:
    """Find a file entry in the Recent list or explain why it is not usable.

    The list mixes file entries with agreement rows, and an agreement can carry the
    same id as the file it was sent from, so an id may appear twice: the file entry is
    the one these actions apply to, whichever comes first.
    """
    items = (await backend().get("/api/v1/recent")).get("items", [])
    matches = [item for item in items if item.get("id") == item_id]
    for item in matches:
        if item.get("kind") != "agreement":
            return item
    if matches:
        raise ToolFailure(
            f"'{item_id}' is an agreement, not a file entry; this action applies to files only "
            "(list_recent_items shows the file entries)."
        )
    raise ToolFailure(f"No Recent item with id '{item_id}'. Use list_recent_items to see the ids.")


async def _set_star(item_id: str, starred: bool) -> dict[str, Any]:
    """PATCH the star flag; turn the backend's bare 404 into something an agent can act on."""
    try:
        return await backend().request(
            "PATCH", f"/api/v1/recent/{path_id(item_id, 'Recent item')}/star", json={"starred": starred}
        )
    except BackendError as exc:
        if exc.status == 404:
            raise ToolFailure(
                f"Recent item not found: there is no file entry with id '{item_id}' in the Recent list. "
                "Use list_recent_items to see the ids; agreements shown there cannot be starred, and a "
                "file that was removed from Recent has no entry to star."
            ) from exc
        raise


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Recent Items"))
    async def list_recent_items(
        starred_only: Annotated[
            bool, Field(description="Only starred items (the Starred page).")
        ] = False,
        shared_only: Annotated[
            bool, Field(description="Only items whose sharing label is not 'Only you' (Shared by you).")
        ] = False,
        include_agreements: Annotated[
            bool,
            Field(description="Also list agreements, which the Welcome page shows among recent files."),
        ] = False,
        name_contains: Annotated[
            str | None,
            Field(
                description="Fragment to look for in the name, as in the app's search box: case, spaces and "
                "punctuation are ignored; the fragment must be unbroken."
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=MAX_PAGE_ROWS, description=f"Most rows to return in this call (1-{MAX_PAGE_ROWS}; default {DEFAULT_PAGE_ROWS})."),
        ] = DEFAULT_PAGE_ROWS,
        offset: Annotated[
            int, Field(ge=0, description="Rows to skip. Use next_offset of the previous call to continue.")
        ] = 0,
        compact: Annotated[
            bool,
            Field(
                description="Return only id, name, kind and opened_at for each item, as JSON without indentation, "
                f"so a higher 'limit' (up to {MAX_PAGE_ROWS}) fits in one call."
            ),
        ] = False,
    ) -> dict[str, Any]:
        """List the Recent items of the Welcome page, most recently opened first.

        Each file item has id, name, kind (pdf/image/doc/...), sharing ('Only you' or
        'Shared'), size_bytes, opened_at, starred and file_path (the folder the file is in).
        Use starred_only for the Starred page and shared_only for files you have shared.
        Agreement rows (kind 'agreement', with completed_count of total_count recipients) are
        left out unless include_agreements is true; they cannot be starred, removed or
        unshared. An agreement row can have the same id as the file it was sent from: star /
        remove / unshare always act on the file entry. Recent holds only what was opened
        lately: list_files has every file.

        The result is paged like list_files, 50 rows at a time unless 'limit' says otherwise:
        'total' is how many items matched, and when 'has_more' is true call again with
        offset=next_offset. compact=true gives the short form. When name_contains matches
        nothing the result says so in 'note'.
        """
        items = (await backend().get("/api/v1/recent")).get("items", [])
        wanted = contains(name_contains)
        out = []
        for item in items:
            is_agreement = item.get("kind") == "agreement"
            if is_agreement and not include_agreements:
                continue
            if starred_only and not item.get("starred"):
                continue
            sharing = str(item.get("sharing") or "")
            if shared_only and (is_agreement or sharing.lower() == "only you" or not sharing):
                continue
            if not wanted(item.get("name")):
                continue
            out.append(item)
        page, result = paged(out, offset, limit, "item(s)", compact=compact, short_form="id, name, kind and opened_at")
        if not out and name_contains and name_contains.strip():
            result["note"] = nothing_contains("name in the Recent list", name_contains) + (
                "" if include_agreements else " Agreements are listed only with include_agreements=true."
            )
        if compact:
            result["items"] = [
                {"id": i.get("id"), "name": i.get("name"), "kind": i.get("kind"), "opened_at": i.get("opened_at")}
                for i in page
            ]
            return dense(result)  # type: ignore[return-value]  # a CallToolResult carrying this dict
        result["items"] = page
        return result

    @mcp.tool(annotations=write("Star Recent Item", destructive=True))
    async def star_recent_item(item_id: ItemId) -> dict[str, Any]:
        """Star a file so it appears on the Starred page (sets starred to 1).

        Works on file entries of the Recent list; unknown ids return "Recent item not found".
        """
        return await _set_star(item_id, True)

    @mcp.tool(annotations=write("Unstar Recent Item", destructive=True))
    async def unstar_recent_item(item_id: ItemId) -> dict[str, Any]:
        """Remove the star from a file so it leaves the Starred page (sets starred to 0).

        Works on file entries of the Recent list (list_recent_items(starred_only=true) shows
        the starred ones); unknown ids return "Recent item not found".
        """
        return await _set_star(item_id, False)

    @mcp.tool(annotations=write("Remove Recent Item", destructive=True))
    async def remove_recent_item(item_id: ItemId) -> dict[str, Any]:
        """Remove one entry from the Recent list ("Remove from recent").

        Only the Recent entry is deleted; the file itself stays in Your Documents. Use
        delete_file to delete the file.
        """
        item = await _recent_file_item(item_id)
        result = await backend().request("DELETE", f"/api/v1/recent/{path_id(item_id, 'Recent item')}")
        return {"removed": int(result.get("cleared", 0)), "item_id": item_id, "name": item.get("name")}

    @mcp.tool(annotations=write("Clear All Recent Items", destructive=True))
    async def clear_recent_items() -> dict[str, Any]:
        """Remove every entry from the Recent list at once ("Clear recent files").

        This cannot be undone. The files themselves are not deleted. Starred and shared
        flags live on the Recent entries, so they are cleared with them.
        """
        result = await backend().request("DELETE", "/api/v1/recent")
        return {"cleared": int(result.get("cleared", 0))}

    @mcp.tool(annotations=write("Unshare File", destructive=True))
    async def unshare_file(item_id: ItemId) -> dict[str, Any]:
        """Stop sharing a file you shared: its sharing label goes from 'Shared' back to
        'Only you' (Recent details rail > Unshare file > Unshare).

        Only files that are currently shared can be unshared; a file that is already
        'Only you' is rejected. list_recent_items(shared_only=true) lists the candidates.
        """
        item = await _recent_file_item(item_id)
        sharing = str(item.get("sharing") or "")
        if sharing.lower() == "only you" or not sharing:
            raise ToolFailure(
                f"'{item.get('name')}' is not shared (sharing is '{sharing or 'Only you'}'), "
                "so there is nothing to unshare."
            )
        updated = await backend().request(
            "PATCH", f"/api/v1/recent/{path_id(item_id, 'Recent item')}/sharing", json={"sharing": "Only you"}
        )
        return {**updated, "previous_sharing": sharing}

    @mcp.tool(annotations=read_only("List Files Shared With Me"))
    async def list_shared_with_me_files(
        name_contains: Annotated[
            str | None,
            Field(
                description="Fragment to look for in the file name, as in the app's search box: case, spaces and "
                "punctuation are ignored; the fragment must be unbroken."
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=MAX_PAGE_ROWS, description=f"Most rows to return in this call (1-{MAX_PAGE_ROWS}; default {DEFAULT_PAGE_ROWS})."),
        ] = DEFAULT_PAGE_ROWS,
        offset: Annotated[
            int, Field(ge=0, description="Rows to skip. Use next_offset of the previous call to continue.")
        ] = 0,
        compact: Annotated[
            bool,
            Field(
                description="Return only id, file_id, name and sender_name for each file, as JSON without "
                f"indentation, so a higher 'limit' (up to {MAX_PAGE_ROWS}) fits in one call."
            ),
        ] = False,
    ) -> dict[str, Any]:
        """List files other people shared with you (the "Shared by others" page), newest share first.

        Each row has id (the id of the share, i.e. of your link to the file), file_id (the
        file itself: pass it to get_pdf_text, get_file and the other reading tools), name,
        content_type, size, sender_id, sender_name, sharing, opened and shared_at.

        The result is paged like list_files, 50 rows at a time unless 'limit' says otherwise:
        'total' is how many files matched, and when 'has_more' is true call again with
        offset=next_offset. compact=true gives the short form. When name_contains matches
        nothing the result says so in 'note'.
        """
        items = (await backend().get("/api/v1/shared-by-others")).get("items", [])
        wanted = contains(name_contains)
        matched = [item for item in items if wanted(item.get("name"))]
        page, result = paged(matched, offset, limit, "file(s)", compact=compact, short_form="id, file_id, name and sender_name")
        if not matched and name_contains and name_contains.strip():
            result["note"] = nothing_contains("file shared with you", name_contains)
        if compact:
            result["items"] = [
                {"id": i.get("id"), "file_id": i.get("file_id"), "name": i.get("name"), "sender_name": i.get("sender_name")}
                for i in page
            ]
            return dense(result)  # type: ignore[return-value]  # a CallToolResult carrying this dict
        result["items"] = page
        return result

    @mcp.tool(annotations=write("Remove Shared File Link", destructive=True))
    async def remove_shared_file_link(
        share_id: Annotated[
            str, Field(description="Share id (the 'id' field) from list_shared_with_me_files.")
        ],
    ) -> dict[str, Any]:
        """Remove a file from your "Shared by others" list (Remove me > Remove Link).

        Only your link to the file is removed; the sender's file is not deleted.
        """
        result = await backend().request("DELETE", f"/api/v1/shared-by-others/{path_id(share_id, 'Shared file')}")
        return {"removed": True, "share_id": result.get("removed", share_id)}
