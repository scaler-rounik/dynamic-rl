"""Connection check: is the backend reachable, what is "today", and who the tools act as."""

from __future__ import annotations

from typing import Any, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.client import BackendError
from taxjar_mcp.tools._common import iso, read_only, today


def current_user() -> Optional[dict[str, Any]]:
    """The signed-in user of this single-account app, as the backend reports it.

    TaxJar has one account and one signed-in user: the team member whose name and login email
    the Business Profile shows (``GET /api/account/profile``; the backend takes the team's
    first member). That user is not necessarily the account's owner — their `role` comes from
    the Users & Roles list. No route takes an acting user from the request, so there is
    nothing for a tool to fill in — this is only reported so an agent knows on whose behalf
    it is working.
    """
    try:
        profile = client.get("/api/account/profile")
    except BackendError as exc:
        if exc.status != 404:
            raise
        return None
    user: dict[str, Any] = {
        "name": " ".join(
            part for part in (profile.get("first_name"), profile.get("last_name")) if part
        ),
        "email": profile.get("email"),
        "business_name": profile.get("business_name"),
    }
    email = str(profile.get("email") or "").lower()
    for row in client.get("/api/account/users") or []:
        if str(row.get("email") or "").lower() == email:
            user["id"] = row.get("id")
            user["role"] = row.get("role")
            break
    return user


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get App Status"))
    def get_app_status() -> dict[str, Any]:
        """Check that the TaxJar app is reachable, tell what "today" is for it, and say who
        the tools act as.

        Returns the backend's health (status, database), `current_date` — the workspace's
        own current date, which is not the terminal's clock and may be frozen: it is the
        default Date of filing and the earliest effective date the state-setting screens
        accept — and `current_user`, the team member TaxJar is signed in as (name, email,
        id, role, business name). The signed-in user is the one the Business Profile shows;
        their role can be `admin` rather than `owner` (list_users shows the whole team).

        Every tool acts as that user. No tool lets a caller act as someone else or choose
        when a change was made: creation and modification times are set by the app itself.
        Use this first when other tools report that the backend cannot be reached.
        """
        health = client.get("/api/health")
        return {
            "backend": {
                "status": health.get("status"),
                "database": health.get("database"),
                "service": health.get("service"),
                "timestamp": health.get("timestamp"),
            },
            "current_date": iso(today()),
            "current_user": current_user(),
        }
