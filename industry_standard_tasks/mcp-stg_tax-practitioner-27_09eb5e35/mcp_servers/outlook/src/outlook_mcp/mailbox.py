"""Folders, messages and the mailbox owner, read through the routes the web UI reads from.

| What | Route |
|---|---|
| the folder tree with counts | ``GET /api/folders`` |
| a folder's messages | ``GET /api/messages?folder_id=..&skip=..&limit=..`` (+ the list's filter params) |
| a message as the reading pane shows it | ``GET /api/messages/{id}`` |
| a whole conversation | ``GET /api/messages/thread/{thread_id}`` |
| categories / signatures | ``GET /api/categories`` / ``GET /api/signatures`` |
| the mailbox owner / the app clock | ``GET /api/users/me`` / ``GET /api/health`` |

Folders are addressed the way people name them: by id, slug (``inbox``, ``trash`` ...), name
(``Deleted Items``) or path (``Inbox/AVA Invoices``). The backend's move and copy routes take
the folder's slug; the folder routes take its id.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client

# The system folders of the folder pane, in its order; ``deletions`` is the hidden recovery bin
# reached from Deleted Items ("Recover items deleted from this folder").
SYSTEM_ORDER = ["inbox", "drafts", "sent", "scheduled", "trash", "junk", "archive", "snoozed", "deletions"]
_ALIASES = {
    "deleted items": "trash", "deleted": "trash", "trash": "trash", "bin": "trash",
    "junk email": "junk", "junk": "junk", "spam": "junk",
    "sent items": "sent", "sent": "sent",
    "inbox": "inbox", "drafts": "drafts", "draft": "drafts", "archive": "archive",
    "snoozed": "snoozed", "scheduled": "scheduled", "deletions": "deletions",
    "recoverable items": "deletions",
}
# Never a destination for moving or copying a message (the UI leaves them out of its Move menus,
# and the backend refuses Drafts): drafts come from compose, Snoozed / Scheduled from their own
# actions, and the Deletions bin only from deleting in Deleted Items.
NOT_A_MOVE_TARGET = {"drafts", "snoozed", "scheduled", "deletions"}


class Folders:
    """One reading of ``GET /api/folders`` with lookups by id, slug, name and path."""

    def __init__(self) -> None:
        payload = client.get("/api/folders")
        self.rows: list[dict[str, Any]] = list((payload or {}).get("folders") or [])
        self.by_id: dict[int, dict[str, Any]] = {int(f["id"]): f for f in self.rows}
        self.by_slug: dict[str, dict[str, Any]] = {str(f["slug"]).lower(): f for f in self.rows}

    def path(self, folder: dict[str, Any]) -> str:
        parts: list[str] = []
        seen: set[int] = set()
        node: dict[str, Any] | None = folder
        while node is not None and int(node["id"]) not in seen:
            seen.add(int(node["id"]))
            parts.append(str(node["name"]))
            parent = node.get("parent_id")
            node = self.by_id.get(int(parent)) if parent is not None else None
        return "/".join(reversed(parts))

    def children(self, folder_id: int | None) -> list[dict[str, Any]]:
        return [f for f in self.rows if f.get("parent_id") == folder_id]

    def is_top_system(self, folder: dict[str, Any]) -> bool:
        return folder.get("folder_type") == "system" and folder.get("parent_id") is None

    def ref(self, folder_id: int | None) -> dict[str, Any] | None:
        """How a result names a folder: id, slug, name and path."""
        if folder_id is None:
            return None
        folder = self.by_id.get(int(folder_id))
        if folder is None:
            return {"folder_id": int(folder_id)}
        return {"folder_id": folder["id"], "slug": folder["slug"], "name": folder["name"], "path": self.path(folder)}

    def names(self) -> str:
        shown = [self.path(f) for f in self.rows if f["slug"] != "deletions"]
        return ", ".join(shown)

    def resolve(self, reference: str | int | None, argument: str = "folder") -> dict[str, Any]:
        """The folder a caller means; refused with the choices when nothing or several match."""
        if reference is None or (isinstance(reference, str) and not reference.strip()):
            raise ToolError(f"Argument '{argument}' is empty; name a folder by id, name or path ({self.names()}).")
        text = str(reference).strip()
        if text.isdigit():
            folder = self.by_id.get(int(text))
            if folder is None:
                raise ToolError(f"No folder with id {text}. Folders: {self.names()}.")
            return folder
        lowered = text.lower().strip("/")
        if lowered in self.by_slug:
            return self.by_slug[lowered]
        alias = _ALIASES.get(lowered)
        if alias:
            if alias in self.by_slug:
                return self.by_slug[alias]
            if alias == "deletions":
                raise ToolError(
                    "The Deletions bin is empty (it does not exist until a message is deleted from Deleted Items)."
                )
            raise ToolError(f"This mailbox has no {text} folder. Folders: {self.names()}.")
        by_path = [f for f in self.rows if self.path(f).lower() == lowered]
        if len(by_path) == 1:
            return by_path[0]
        by_name = [f for f in self.rows if str(f["name"]).strip().lower() == lowered]
        if len(by_name) == 1:
            return by_name[0]
        if len(by_name) > 1:
            choices = ", ".join(f"'{self.path(f)}' (id {f['id']})" for f in by_name)
            raise ToolError(f"Several folders are named '{text}': {choices}. Give the path or the id.")
        raise ToolError(f"No folder named '{text}'. Folders: {self.names()}.")


def me() -> dict[str, Any]:
    """The signed-in mailbox owner, as the backend reports it (``GET /api/users/me``)."""
    return client.get("/api/users/me") or {}


def load_message(message_id: int) -> dict[str, Any]:
    """A message as the reading pane loads it (``GET /api/messages/{id}``)."""
    return client.get(
        f"/api/messages/{int(message_id)}",
        not_found=(
            f"No message with id {message_id}. Message ids come from list_messages, search_messages, "
            "get_conversation and get_message."
        ),
    )


def load_thread(thread_id: int) -> list[dict[str, Any]]:
    """Every message of a conversation, oldest first (``GET /api/messages/thread/{id}``)."""
    return list(client.get(f"/api/messages/thread/{int(thread_id)}") or [])


def categories() -> list[dict[str, Any]]:
    return list(client.get("/api/categories") or [])


def resolve_category(reference: str | int, cats: list[dict[str, Any]] | None = None, argument: str = "category") -> dict[str, Any]:
    """A category by id or name (case-insensitive)."""
    cats = categories() if cats is None else cats
    text = str(reference).strip()
    if not text:
        raise ToolError(f"Argument '{argument}' is empty; name a category by id or name.")
    names = ", ".join(f"'{c['name']}' (id {c['id']})" for c in cats) or "none"
    if text.isdigit():
        found = [c for c in cats if int(c["id"]) == int(text)]
        if found:
            return found[0]
    found = [c for c in cats if str(c["name"]).strip().lower() == text.lower()]
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        raise ToolError(f"Several categories are named '{text}'; give the id. Categories: {names}.")
    raise ToolError(f"No category '{text}'. Categories: {names}.")


def signatures() -> list[dict[str, Any]]:
    return list(client.get("/api/signatures") or [])


def resolve_signature(reference: str | int, sigs: list[dict[str, Any]] | None = None, argument: str = "signature") -> dict[str, Any]:
    sigs = signatures() if sigs is None else sigs
    text = str(reference).strip()
    if not text:
        raise ToolError(f"Argument '{argument}' is empty; name a signature by id or name.")
    names = ", ".join(f"'{s['name']}' (id {s['id']})" for s in sigs) or "none (the mailbox has no signature)"
    if text.isdigit():
        found = [s for s in sigs if int(s["id"]) == int(text)]
        if found:
            return found[0]
    found = [s for s in sigs if str(s["name"]).strip().lower() == text.lower()]
    if found:
        return found[0]
    raise ToolError(f"No signature '{text}'. Signatures: {names}.")


def rules() -> list[dict[str, Any]]:
    return list(client.get("/api/mail-rules") or [])


def resolve_rule(reference: str | int, all_rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    all_rules = rules() if all_rules is None else all_rules
    text = str(reference).strip()
    names = ", ".join(f"'{r['name']}' (id {r['id']})" for r in all_rules) or "none"
    if text.isdigit():
        found = [r for r in all_rules if int(r["id"]) == int(text)]
        if found:
            return found[0]
    found = [r for r in all_rules if str(r["name"]).strip().lower() == text.lower()]
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        raise ToolError(f"Several rules are named '{text}'; give the id. Rules: {names}.")
    raise ToolError(f"No rule '{text}'. Rules: {names}.")
