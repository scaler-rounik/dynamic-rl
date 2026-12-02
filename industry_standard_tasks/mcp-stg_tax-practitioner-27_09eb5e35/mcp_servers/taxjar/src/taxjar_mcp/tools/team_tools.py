"""Team management (Account → Users & Roles): list users, invite, remove an invitation."""

from __future__ import annotations

from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.tools._common import clean_text, fail, read_only, write

USERS_PATH = "/api/account/users"
PROFILE_PATH = "/api/account/profile"


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Users"))
    def list_users() -> dict[str, Any]:
        """List the account's team members (Account → Users & Roles): id, display name,
        email, role (`owner`, `admin`, `member` or `invited`) and the status the table shows:
        `Owner` for the account owner, `Active` for a member who has accepted (stored status
        active), `Invited` for a pending invitation.

        Use it to find the `user_id` that remove_user_invitation needs.
        """
        users = client.get(USERS_PATH)
        return {"users": users, "total": len(users)}

    @mcp.tool(annotations=write("Invite User", destructive=False))
    def invite_user(
        email: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        role: Literal["member", "admin"] = "member",
    ) -> dict[str, Any]:
        """Invite a new team member (Users & Roles → "Invite new user" → "Send invitation").
        Creates a user in `invited` status on the current business profile.

        - email: required; must look like something@domain.tld. The server answers 422 if it
          is malformed or if a user with that email already exists.
        - first_name / last_name: optional, trimmed, max 255 characters.
        - role: `member` (default) or `admin` — the Role dropdown's Member / Admin, sent
          lower-cased.
        """
        payload = {
            "first_name": clean_text(first_name or "", "first_name"),
            "last_name": clean_text(last_name or "", "last_name"),
            "email": clean_text(email, "email"),
            "role": role,
        }
        if not payload["email"]:
            fail("email: an email address is required to send an invitation.")
        return {"invited": client.post(USERS_PATH, payload)}

    @mcp.tool(annotations=write("Remove User Invitation", destructive=True))
    def remove_user_invitation(
        user_id: Optional[int] = None, email: Optional[str] = None
    ) -> dict[str, Any]:
        """Remove a team member's invitation (Users & Roles → "Remove" on a row → confirm).
        The user row is deleted and the invitation link revoked; this cannot be undone.

        Identify the user by `user_id` (from list_users) or by exact `email`. The Remove link
        is offered on every non-owner row, `Active` members included, so check list_users'
        `status` before removing anyone. The account owner cannot be removed (the server
        answers 422). Nor can the signed-in user (get_app_status.current_user): the backend
        would delete that row too, and TaxJar would then be signed in as someone else, so
        this tool refuses it and nothing is removed. The result's `removed` is the row as it
        was listed, with its `status`.
        """
        if user_id is None and not (email or "").strip():
            fail("Pass user_id (from list_users) or email to say which invitation to remove.")
        users = client.get(USERS_PATH)
        if user_id is None:
            wanted = (email or "").strip().lower()
            matches = [u for u in users if str(u.get("email", "")).lower() == wanted]
            if not matches:
                fail(f"email: no user with email '{email}'. Use list_users to see the team.")
            target = matches[0]
        else:
            matches = [u for u in users if u.get("id") == user_id]
            if not matches:
                fail(f"user_id: no user with id {user_id}. Use list_users to see the team.")
            target = matches[0]
            if email and str(target.get("email", "")).lower() != email.strip().lower():
                fail(
                    f"user_id {user_id} is {target.get('email')}, which does not match email "
                    f"'{email}'. Pass only one of them, or make them agree."
                )
        # The owner is refused by the backend itself (422); any other row it would delete.
        signed_in = (
            str((client.get(PROFILE_PATH) or {}).get("email") or "").strip().lower()
            if target.get("role") != "owner"
            else ""
        )
        if signed_in and str(target.get("email") or "").strip().lower() == signed_in:
            fail(
                f"user_id {target['id']} ({target.get('email')}) is the signed-in user, the one "
                "the Business Profile shows and every tool acts as. Removing that row would "
                "make TaxJar sign in as another team member, which no tool may do; nothing "
                "was removed."
            )
        client.delete(
            f"{USERS_PATH}/{target['id']}",
            not_found=f"user_id: no user with id {target['id']}.",
        )
        return {"removed": target}
