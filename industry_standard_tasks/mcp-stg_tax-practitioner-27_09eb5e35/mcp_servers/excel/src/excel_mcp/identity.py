"""Who acts: always the app's current user, asked from the backend, never a tool input.

The backend has no session: the web UI acts as one configured user and loads that user's record
when it starts (``AppProvider`` in ``contexts/AppContext.tsx``). Routes that take the actor from
the request (``user_id`` on comments and notes, ``owner_id`` on workbooks and folders,
``shared_by`` on shares, ``created_by`` on links) are filled from here, so no caller can post as,
share as or own on behalf of somebody else.

Two builds of the app are in use and they ask differently:

* the build pinned by the suite (``rl_ms_excel`` at ``e3a51bc3`` and later) asks
  ``GET /api/users/me``, which returns the user ``config.yaml`` names (``login.user_id``);
* the build in the suite image of 2026-10-04 (``3df639f0``) has no such route and asks
  ``GET /api/users/1`` (``FALLBACK_USER_ID``).

The first call finds out which build answers (an earlier build rejects ``/users/me`` as a
malformed user id) and remembers it; :func:`newer_ui` tells the other modules, because a few
of the UI's save rules changed between the two builds as well (``model.apply_build_rules``).
"""

from __future__ import annotations

from typing import Any

from excel_mcp import config
from excel_mcp.client import backend
from excel_mcp.errors import BackendError, ExcelToolError

# None until the first call has asked the backend.
_me_route: bool | None = None


def _no_user() -> ExcelToolError:
    return ExcelToolError(
        "The app has no current user (the account the web UI signs in as does not exist in this "
        "backend), so nothing can be created or changed."
    )


async def _current_user_row() -> dict[str, Any]:
    global _me_route
    if _me_route is not False:
        try:
            user: dict[str, Any] = await backend.get("/users/me")
            _me_route = True
            return user
        except BackendError as exc:
            detail: str = str(exc.detail).lower()
            if exc.status == 404 and "configured" in detail:
                _me_route = True
                raise _no_user() from exc
            if exc.status not in (404, 405, 422):
                raise
            # An earlier build: "/users/me" is read as a user id and refused.
            _me_route = False
    try:
        return await backend.get(f"/users/{config.UI_USER_ID}")
    except BackendError as exc:
        if exc.status == 404:
            raise _no_user() from exc
        raise


async def current_user() -> dict[str, Any]:
    """The acting user's record ``{id, email, name}`` as the backend holds it now."""
    user = await _current_user_row()
    if user.get("is_deleted"):
        raise ExcelToolError("The app's current user account is deleted; nothing can be created or changed.")
    return {"id": int(user["id"]), "email": user.get("email"), "name": user.get("name")}


async def newer_ui() -> bool:
    """Whether the backend is the build whose UI has ``/users/me`` (the suite's pinned build).

    That build's UI also saves ISO date text as ``data_type`` "date", asks the backend to
    name a new untitled workbook, freezes exactly column A for Freeze First Column and files
    workbooks in folders from the home page.
    """
    if _me_route is None:
        try:
            await _current_user_row()
        except ExcelToolError:
            pass
    return bool(_me_route)


async def user_directory() -> dict[int, dict[str, Any]]:
    """Every user by id (``GET /api/users``), for showing names next to user ids."""
    users: dict[int, dict[str, Any]] = {}
    skip: int = 0
    while True:
        page = await backend.get("/users", skip=skip, limit=1000)
        batch: list[dict[str, Any]] = page.get("users") or []
        for row in batch:
            users[int(row["id"])] = row
        skip += len(batch)
        if not batch or skip >= int(page.get("total", 0)):
            return users


def person(users: dict[int, dict[str, Any]], user_id: Any) -> dict[str, Any] | None:
    """``{id, name, email}`` for a user id, or just the id when the user is unknown."""
    if user_id is None:
        return None
    row = users.get(int(user_id))
    if row is None:
        return {"id": int(user_id)}
    return {"id": int(user_id), "name": row.get("name"), "email": row.get("email")}
