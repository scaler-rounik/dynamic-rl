"""Comments on a file, plus the people directory used for @mentions and recipients."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from acrobat_mcp.client import BackendClient, backend
from acrobat_mcp.tools._common import ToolFailure, app_clock, js_iso, path_id, read_only, write

FileId = Annotated[str, Field(description="File id from list_files or list_shared_with_me_files (file_id).")]
Mentions = Annotated[
    list[str] | None,
    Field(
        description="People to @mention, by name or email (from list_users). Each is added to the "
        "text as '@handle' (the email's local part, e.g. '@marcus.webb') unless already present."
    ),
]


def mention_handle(user: dict[str, Any]) -> str:
    """The composer's handle for a user: the email's local part, lower-cased
    (``handleFromEmail`` in ``frontend/components/Viewer/CommentsPanel.tsx``)."""
    local = str(user.get("email", "")).split("@")[0].strip()
    if local:
        return local.lower()
    return ".".join(str(user.get("name", "")).strip().lower().split())


async def _with_mentions(client: BackendClient, text: str, mentions: list[str] | None) -> str:
    """Append ``@handle`` tokens the way the composer's mention popover inserts them."""
    if not mentions:
        return text
    users = (await client.get("/api/v1/users")).get("items", [])
    lookup: dict[str, dict[str, Any]] = {}
    for user in users:
        for key in (user.get("name"), user.get("email"), user.get("id"), mention_handle(user)):
            if key:
                lookup[str(key).lower()] = user
    out = text.rstrip()
    for wanted in mentions:
        user = lookup.get(wanted.strip().lstrip("@").lower())
        if user is None:
            known = ", ".join(sorted(str(u.get("name")) for u in users))
            raise ToolFailure(f"Cannot mention {wanted!r}: no such user. People you can mention: {known}.")
        token = f"@{mention_handle(user)}"
        if token.lower() not in out.lower():
            out = f"{out} {token}" if out else token
    return out


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get Current User"))
    async def get_current_user() -> dict[str, Any]:
        """Who you are in the app, and the workspace's current date.

        Returns id, name and email of the signed-in user (agreements are sent in this name, and
        this is the email to use when signing as yourself), plus 'today' (YYYY-MM-DD) and
        'current_time' (ISO 8601, UTC): the workspace's own current date and time, which is not
        the clock of the machine you run on. It is also the date entered in a date-of-signing
        field. The created / sent / updated times the app records on rows can follow another
        clock, so a row's own time is read from the row.
        """
        client = backend()
        profile = await client.get("/api/v1/profile")
        now = await app_clock(client)
        return {
            **(profile if isinstance(profile, dict) else {}),
            "today": now.date().isoformat() if now else None,
            "current_time": js_iso(now) if now else None,
        }

    @mcp.tool(annotations=read_only("List Users"))
    async def list_users() -> dict[str, Any]:
        """List the other people in the app (id, name, email, mention_handle): the people you can
        @mention in comments. The current user is not included; see get_current_user."""
        items = (await backend().get("/api/v1/users")).get("items", [])
        users = [{**u, "mention_handle": f"@{mention_handle(u)}"} for u in items]
        return {"total": len(users), "users": users}

    @mcp.tool(annotations=read_only("List Comments"))
    async def list_comments(file_id: FileId) -> dict[str, Any]:
        """List the comments on a file as threads, oldest first (the Viewer's Comments panel).
        Each thread is a top-level comment (id, author_name, author_email, text, created_at)
        with its 'replies' in the same shape; comment_count counts comments and replies
        together. A reply is always attached to a top-level comment's id."""
        items = (await backend().get(f"/api/v1/files/{path_id(file_id, 'File')}/comments")).get("items", [])
        threads: dict[str, dict[str, Any]] = {}
        order: list[str] = []
        for item in items:
            if item.get("parent_id") is None:
                threads[item["id"]] = {**item, "replies": []}
                order.append(item["id"])
        for item in items:
            parent = item.get("parent_id")
            if parent is not None and parent in threads:
                threads[parent]["replies"].append(item)
        return {
            "file_id": file_id,
            "comment_count": len(items),
            "threads": [threads[i] for i in order],
        }

    @mcp.tool(annotations=write("Add Comment", destructive=False))
    async def add_comment(
        file_id: FileId,
        text: Annotated[str, Field(min_length=1, max_length=4000, description="The comment text.")],
        mentions: Mentions = None,
    ) -> dict[str, Any]:
        """Post a new top-level comment on a file (Viewer > Comments panel > Add a comment > Post).

        The text is required (blank text is rejected) and limited to 4000 characters. Use
        'mentions' to @mention people from list_users. This always starts a new thread; it
        does not answer an existing comment. Returns the created comment with its id.
        """
        client = backend()
        if not text.strip():
            raise ToolFailure("'text' cannot be blank.")
        body = {"text": await _with_mentions(client, text, mentions)}
        return await client.request("POST", f"/api/v1/files/{path_id(file_id, 'File')}/comments", json=body)

    @mcp.tool(annotations=write("Reply to Comment", destructive=False))
    async def reply_to_comment(
        file_id: FileId,
        parent_comment_id: Annotated[
            str, Field(description="Id of the comment to reply to (from list_comments).")
        ],
        text: Annotated[str, Field(min_length=1, max_length=4000, description="The reply text.")],
        mentions: Mentions = None,
    ) -> dict[str, Any]:
        """Reply to an existing comment on a file. The reply is stored under the thread's
        top-level comment (replying to a reply attaches to the same thread).

        The parent comment must exist and belong to the same file; otherwise the call is
        rejected. Blank text is rejected.
        """
        client = backend()
        if not text.strip():
            raise ToolFailure("'text' cannot be blank.")
        body = {
            "text": await _with_mentions(client, text, mentions),
            "parent_id": parent_comment_id,
        }
        return await client.request("POST", f"/api/v1/files/{path_id(file_id, 'File')}/comments", json=body)
