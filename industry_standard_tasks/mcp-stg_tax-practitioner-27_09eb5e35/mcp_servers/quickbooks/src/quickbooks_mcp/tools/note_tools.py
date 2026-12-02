"""Notes tab of the customer and vendor pages: notes, the star, and the comment thread under each note.

The app signs every note and comment with its own author (the backend's default, the signed-in
QuickBooks user 'Qbo_user'); no tool input chooses it.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, read_only, require_found, result


CustomerId = Annotated[int, Field(description="Customer id.")]
VendorId = Annotated[int, Field(description="Vendor id.")]
CustomerNoteId = Annotated[int, Field(description="Note id (from list_customer_notes).")]
VendorNoteId = Annotated[int, Field(description="Note id (from list_vendor_notes).")]
CommentId = Annotated[int, Field(description="Comment id (from the note's comments).")]


async def _note(base: str, owner_id: int, note_id: int, owner: str) -> dict[str, Any]:
    notes = await store.fetch_rows(f"/{base}/{owner_id}/notes", "notes")
    for note in notes:
        if note.get("id") == note_id:
            return note
    raise ToolError(f"Note not found: {owner} {owner_id} has no note with id {note_id} (argument 'note_id').")


def _register_party(mcp: FastMCP, party: str, base: str) -> None:
    """Register the notes tools of one party ('customer' or 'vendor')."""
    label = party.capitalize()
    owner_arg = f"{party}_id"

    async def owner_exists(owner_id: int) -> None:
        await require_found(f"/{base}/{owner_id}", label, owner_arg, owner_id)

    async def list_notes(owner_id: int, starred_only: bool = False) -> dict[str, Any]:
        await owner_exists(owner_id)
        notes = await store.fetch_rows(f"/{base}/{owner_id}/notes", "notes", starred_only="true" if starred_only else None)
        return {"total": len(notes), "items": notes}

    async def create_note(owner_id: int, title: str = "", body: str = "") -> dict[str, Any]:
        await owner_exists(owner_id)
        if not (title or "").strip() and not (body or "").strip():
            raise ToolError("A note needs a 'title' or a 'body' (the editor's Post button stays disabled otherwise).")
        created = await client.post(f"/{base}/{owner_id}/notes", {"title": title or "", "body": body or ""})
        return result("created", "Note", created, id=(created or {}).get("id"))

    async def update_note(owner_id: int, note_id: int, title: str | None = None, body: str | None = None,
                          starred: bool | None = None) -> dict[str, Any]:
        await owner_exists(owner_id)
        changes = compact({"title": title, "body": body, "starred": starred})
        nothing_to_change(changes, f"update_{party}_note")
        await _note(base, owner_id, note_id, party)
        updated = await client.patch(f"/{base}/{owner_id}/notes/{note_id}", changes)
        return result("updated", "Note", updated, id=note_id)

    async def delete_note(owner_id: int, note_id: int) -> dict[str, Any]:
        await owner_exists(owner_id)
        note = await _note(base, owner_id, note_id, party)
        await client.delete(f"/{base}/{owner_id}/notes/{note_id}")
        return result("deleted", "Note", {"id": note_id, "title": note.get("title"),
                                          "comments_removed": len(note.get("comments") or [])}, id=note_id)

    async def add_comment(owner_id: int, note_id: int, text: str) -> dict[str, Any]:
        await owner_exists(owner_id)
        if not (text or "").strip():
            raise ToolError("Argument 'text' is required and cannot be blank.")
        await _note(base, owner_id, note_id, party)
        created = await client.post(f"/{base}/{owner_id}/notes/{note_id}/comments", {"text": text})
        return result("created", "Comment", created, id=(created or {}).get("id"))

    async def comment_of(owner_id: int, note_id: int, comment_id: int) -> dict[str, Any]:
        note = await _note(base, owner_id, note_id, party)
        for comment in note.get("comments") or []:
            if comment.get("id") == comment_id:
                return comment
        raise ToolError(f"Comment not found: note {note_id} has no comment with id {comment_id} (argument 'comment_id').")

    async def update_comment(owner_id: int, note_id: int, comment_id: int, text: str) -> dict[str, Any]:
        await owner_exists(owner_id)
        if not (text or "").strip():
            raise ToolError("Argument 'text' is required and cannot be blank.")
        await comment_of(owner_id, note_id, comment_id)
        updated = await client.patch(f"/{base}/{owner_id}/notes/{note_id}/comments/{comment_id}", {"text": text})
        return result("updated", "Comment", updated, id=comment_id)

    async def delete_comment(owner_id: int, note_id: int, comment_id: int) -> dict[str, Any]:
        await owner_exists(owner_id)
        comment = await comment_of(owner_id, note_id, comment_id)
        await client.delete(f"/{base}/{owner_id}/notes/{note_id}/comments/{comment_id}")
        return result("deleted", "Comment", {"id": comment_id, "text": comment.get("text")}, id=comment_id)

    # Each tool is a thin wrapper so that its argument is named after the party (customer_id / vendor_id).
    if party == "customer":
        @mcp.tool(name="list_customer_notes", annotations=read_only("List customer notes"))
        async def _list(customer_id: CustomerId, starred_only: Annotated[bool, Field(description="Only starred notes (the tab's Starred filter).")] = False) -> dict[str, Any]:
            """The Notes tab of a customer page: every note (title, body, author, starred, dates), newest first,
            each with its comment thread."""
            return await list_notes(customer_id, starred_only)

        @mcp.tool(name="create_customer_note", annotations=additive("Create customer note"))
        async def _create(customer_id: CustomerId, title: Annotated[str, Field(description="Note title.")] = "",
                          body: Annotated[str, Field(description="Note text (HTML allowed, as the editor stores it).")] = "") -> dict[str, Any]:
            """Post a new note on a customer's Notes tab."""
            return await create_note(customer_id, title, body)

        @mcp.tool(name="update_customer_note", annotations=destructive("Update or star customer note"))
        async def _update(customer_id: CustomerId, note_id: CustomerNoteId, title: str | None = None, body: str | None = None,
                          starred: Annotated[bool | None, Field(description="true stars the note (the star icon), false unstars it.")] = None) -> dict[str, Any]:
            """Edit a customer note's title / body (the note's Edit menu) and/or star or unstar it."""
            return await update_note(customer_id, note_id, title, body, starred)

        @mcp.tool(name="delete_customer_note", annotations=destructive("Delete customer note"))
        async def _delete(customer_id: CustomerId, note_id: CustomerNoteId) -> dict[str, Any]:
            """Delete a customer note; its comments are deleted with it."""
            return await delete_note(customer_id, note_id)

        @mcp.tool(name="add_customer_note_comment", annotations=additive("Comment on customer note"))
        async def _comment(customer_id: CustomerId, note_id: CustomerNoteId, text: Annotated[str, Field(description="Comment text.")]) -> dict[str, Any]:
            """Add a comment to a customer note's thread ('Add comment...')."""
            return await add_comment(customer_id, note_id, text)

        @mcp.tool(name="update_customer_note_comment", annotations=destructive("Edit customer note comment"))
        async def _edit_comment(customer_id: CustomerId, note_id: CustomerNoteId, comment_id: CommentId,
                                text: Annotated[str, Field(description="New comment text.")]) -> dict[str, Any]:
            """Edit the text of a comment on a customer note."""
            return await update_comment(customer_id, note_id, comment_id, text)

        @mcp.tool(name="delete_customer_note_comment", annotations=destructive("Delete customer note comment"))
        async def _delete_comment(customer_id: CustomerId, note_id: CustomerNoteId, comment_id: CommentId) -> dict[str, Any]:
            """Delete a comment from a customer note."""
            return await delete_comment(customer_id, note_id, comment_id)
    else:
        @mcp.tool(name="list_vendor_notes", annotations=read_only("List vendor notes"))
        async def _vlist(vendor_id: VendorId, starred_only: Annotated[bool, Field(description="Only starred notes (the tab's Starred filter).")] = False) -> dict[str, Any]:
            """The Notes tab of a vendor page: every note (title, body, author, starred, dates), newest first, each
            with its comment thread."""
            return await list_notes(vendor_id, starred_only)

        @mcp.tool(name="create_vendor_note", annotations=additive("Create vendor note"))
        async def _vcreate(vendor_id: VendorId, title: Annotated[str, Field(description="Note title.")] = "",
                           body: Annotated[str, Field(description="Note text (HTML allowed, as the editor stores it).")] = "") -> dict[str, Any]:
            """Post a new note on a vendor's Notes tab."""
            return await create_note(vendor_id, title, body)

        @mcp.tool(name="update_vendor_note", annotations=destructive("Update or star vendor note"))
        async def _vupdate(vendor_id: VendorId, note_id: VendorNoteId, title: str | None = None, body: str | None = None,
                           starred: Annotated[bool | None, Field(description="true stars the note (the star icon), false unstars it.")] = None) -> dict[str, Any]:
            """Edit a vendor note's title / body (the note's Edit menu) and/or star or unstar it."""
            return await update_note(vendor_id, note_id, title, body, starred)

        @mcp.tool(name="delete_vendor_note", annotations=destructive("Delete vendor note"))
        async def _vdelete(vendor_id: VendorId, note_id: VendorNoteId) -> dict[str, Any]:
            """Delete a vendor note; its comments are deleted with it."""
            return await delete_note(vendor_id, note_id)

        @mcp.tool(name="add_vendor_note_comment", annotations=additive("Comment on vendor note"))
        async def _vcomment(vendor_id: VendorId, note_id: VendorNoteId, text: Annotated[str, Field(description="Comment text.")]) -> dict[str, Any]:
            """Add a comment to a vendor note's thread ('Add comment...')."""
            return await add_comment(vendor_id, note_id, text)

        @mcp.tool(name="update_vendor_note_comment", annotations=destructive("Edit vendor note comment"))
        async def _vedit_comment(vendor_id: VendorId, note_id: VendorNoteId, comment_id: CommentId,
                                 text: Annotated[str, Field(description="New comment text.")]) -> dict[str, Any]:
            """Edit the text of a comment on a vendor note."""
            return await update_comment(vendor_id, note_id, comment_id, text)

        @mcp.tool(name="delete_vendor_note_comment", annotations=destructive("Delete vendor note comment"))
        async def _vdelete_comment(vendor_id: VendorId, note_id: VendorNoteId, comment_id: CommentId) -> dict[str, Any]:
            """Delete a comment from a vendor note."""
            return await delete_comment(vendor_id, note_id, comment_id)


def register(mcp: FastMCP) -> None:
    _register_party(mcp, "customer", "customers")
    _register_party(mcp, "vendor", "vendors")
