"""Sharing a workbook with people and through links."""

from __future__ import annotations

import re
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from excel_mcp.client import backend, path_text, workbook_ref
from excel_mcp.errors import BackendError, ExcelToolError
from excel_mcp.identity import current_user, person, user_directory
from excel_mcp.model import fetch_workbook_full
from excel_mcp.tools._common import additive, destructive, read_only

Permission = Literal["edit", "view"]
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _share(row: dict[str, Any], users: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": row["id"], "workbook_id": row["workbook_id"],
        "shared_with_user_id": row["shared_with_user_id"], "permission": row.get("permission"),
        "shared_by": row.get("shared_by"), "shared_at": row.get("shared_at"),
    }
    user = (users or {}).get(row["shared_with_user_id"])
    if user:
        out["email"], out["name"] = user.get("email"), user.get("name")
    if users is not None and row.get("shared_by") is not None:
        out["shared_by_user"] = person(users, row.get("shared_by"))
    return out


def _link(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "workbook_id": row["workbook_id"], "link_token": row["link_token"],
        "permission": row.get("permission"), "is_active": bool(row.get("is_active")),
        "expires_at": row.get("expires_at"), "created_by": row.get("created_by"),
        "access_count": row.get("access_count"), "has_password": bool(row.get("has_password")),
        "url_path": f"/workbook/{row['workbook_id']}?token={row['link_token']}",
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Shares"))
    async def list_shares(workbook_id: str) -> dict[str, Any]:
        """List who has access to a workbook (Share > Manage Access), with share ids.

        `owner` is the workbook's owner. `shares` has one entry per person it is shared
        with: the share id (needed to change or revoke it), the user's id, email and name,
        the permission ('view', 'comment' or 'edit'), who shared it and when. `links`
        counts its shareable links (see list_share_links). An empty `shares` list means
        nobody but the owner has direct access.
        """
        wb = await fetch_workbook_full(workbook_id)
        page = await backend.get(f"/shares/workbook/{workbook_ref(workbook_id)}", limit=1000)
        users = await user_directory()
        shares = [_share(s, users) for s in page.get("shares") or []]
        links = await backend.get(f"/links/workbook/{workbook_ref(workbook_id)}", limit=1000)
        return {
            "workbook_id": workbook_id, "title": wb.get("title"),
            "owner": person(users, wb.get("owner_id")),
            "total": len(shares), "shares": shares,
            "links": len((links or {}).get("links") or []),
        }

    @mcp.tool(annotations=read_only("List Share Links"))
    async def list_share_links(workbook_id: str) -> dict[str, Any]:
        """List a workbook's shareable links (Manage Access > Links), with link ids."""
        await fetch_workbook_full(workbook_id)
        page = await backend.get(f"/links/workbook/{workbook_ref(workbook_id)}", limit=1000)
        links = [_link(row) for row in page.get("links") or []]
        return {"workbook_id": workbook_id, "total": len(links), "links": links}

    @mcp.tool(annotations=destructive("Share Workbook"))
    async def share_workbook(workbook_id: str, email: str, permission: Permission = "edit") -> dict[str, Any]:
        """Share a workbook with a person by email address (Share > People > Send).

        `permission` is 'edit' ("Can edit", the dialog's default) or 'view' ("Can view").
        If no user has that email, a user account is created for it first, exactly as the
        Share dialog does. Sharing again with the same person updates their permission
        instead of adding a second share. The share is recorded as made by the current user.
        """
        address: str = (email or "").strip()
        if not _EMAIL_RE.match(address):
            raise ExcelToolError(f"email: '{email}' is not a valid email address.")
        await fetch_workbook_full(workbook_id)
        created_user: bool = False
        try:
            user = await backend.get(f"/users/email/{path_text(address, 'email')}")
        except BackendError as exc:
            if exc.status != 404:
                raise
            local: str = address.split("@")[0]
            name: str = re.sub(r"\b\w", lambda m: m.group(0).upper(), re.sub(r"[._-]", " ", local))
            user = await backend.post("/users", json={"email": address, "name": name})
            created_user = True
        share = await backend.post("/shares", json={
            "workbook_id": workbook_id, "shared_with_user_id": user["id"],
            "shared_by": (await current_user())["id"], "permission": permission,
        })
        return {**_share(share, {user["id"]: user}), "user_created": created_user}

    @mcp.tool(annotations=destructive("Update Share Permission"))
    async def update_share_permission(share_id: int, permission: Permission) -> dict[str, Any]:
        """Change an existing share's permission (Manage Access > permission dropdown > Apply).

        `permission` is 'edit' ("Can edit") or 'view' ("Can view"). Find `share_id` with
        list_shares.
        """
        try:
            return _share(await backend.patch(f"/shares/{share_id}", json={"permission": permission}))
        except BackendError as exc:
            if exc.status == 404:
                raise ExcelToolError(f"share_id: no share with id {share_id}. Use list_shares.") from exc
            raise

    @mcp.tool(annotations=destructive("Revoke Share"))
    async def revoke_share(share_id: int) -> dict[str, Any]:
        """Remove a person's access to a shared workbook ("No direct access" > Apply).

        Deletes the share. Find `share_id` with list_shares.
        """
        try:
            await backend.delete(f"/shares/{share_id}")
        except BackendError as exc:
            if exc.status == 404:
                raise ExcelToolError(f"share_id: no share with id {share_id}. Use list_shares.") from exc
            raise
        return {"revoked": True, "share_id": share_id}

    @mcp.tool(annotations=additive("Create Share Link"))
    async def create_share_link(
        workbook_id: str, permission: Permission = "edit", reuse_existing: bool = True,
    ) -> dict[str, Any]:
        """Create a shareable link for a workbook (Share > Copy Link).

        As the Copy Link button does, an existing active link is returned instead of
        creating another one; pass `reuse_existing=false` to always create a new link.
        `permission` ('edit' or 'view') applies to a newly created link. The result has
        the link id, its token and the URL path that opens the workbook.
        """
        await fetch_workbook_full(workbook_id)
        if reuse_existing:
            page = await backend.get(f"/links/workbook/{workbook_ref(workbook_id)}", limit=1000)
            active = next((row for row in page.get("links") or [] if row.get("is_active")), None)
            if active is not None:
                return {**_link(active), "created": False}
        created = await backend.post("/links", json={
            "workbook_id": workbook_id, "created_by": (await current_user())["id"],
            "permission": permission, "expires_at": None,
        })
        return {**_link(created), "created": True}

    @mcp.tool(annotations=destructive("Delete Share Link"))
    async def delete_share_link(link_id: int) -> dict[str, Any]:
        """Delete a shareable link so it stops working (Manage Access > Links > Delete).

        Find `link_id` with list_share_links.
        """
        try:
            await backend.delete(f"/links/{link_id}")
        except BackendError as exc:
            if exc.status == 404:
                raise ExcelToolError(f"link_id: no link with id {link_id}. Use list_share_links.") from exc
            raise
        return {"deleted": True, "link_id": link_id}
