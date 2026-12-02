"""Read tools: connection, profile, folder pane, message list, search, reading pane, conversation."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, clock, mailbox
from outlook_mcp.mailbox import Folders
from outlook_mcp.tools._common import message_row, message_view, read_only

ListFilter = Literal["unread", "flagged", "has_files", "to_me", "mentions_me", "high_importance"]
_FILTER_PARAMS = {
    "unread": "is_read", "flagged": "is_flagged", "has_files": "has_attachments",
    "to_me": "recipient_email", "mentions_me": "mentions_user", "high_importance": "importance",
}
_SLOW_NOTE = (
    "The app answers this slowly on a large folder (listing the 14,000-message Inbox takes it one to two "
    "minutes); smaller folders and searches by sender or subject come back in seconds."
)


def _page(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise ToolError("Argument 'page' must be 1 or more.")
    if not 1 <= page_size <= 100:
        raise ToolError("Argument 'page_size' must be between 1 and 100 (the app's own limit).")
    return (page - 1) * page_size, page_size


def _paging(total: int, page: int, page_size: int, returned: int) -> dict[str, Any]:
    more = (page - 1) * page_size + returned < total
    return {"total": total, "page": page, "page_size": page_size, "returned": returned, "has_more": more,
            "next_page": page + 1 if more else None}


def folder_tree(folders: Folders, expand: list[str], include_subfolders: bool) -> tuple[list[dict[str, Any]], list[str]]:
    """The folder pane: system folders in the pane's order, then the user's own top-level folders.

    As in the pane, the system folders that hold subfolders start expanded (their direct children
    are listed); a user folder's subfolders stay collapsed until it is expanded.
    """
    expanded: set[int] = set()
    for ref in expand:
        expanded.add(int(folders.resolve(ref, "expand")["id"]))
    entries: list[dict[str, Any]] = []
    collapsed: list[str] = []

    def add(folder: dict[str, Any], depth: int) -> None:
        kids = sorted(folders.children(int(folder["id"])), key=lambda f: (f.get("sort_order") or 0, f["id"]))
        entry = {
            "folder_id": folder["id"],
            "name": folder["name"],
            "slug": folder["slug"],
            "path": folders.path(folder),
            "folder_type": folder["folder_type"],
            "parent_id": folder.get("parent_id"),
            "depth": depth,
            "total_count": folder.get("total_count", 0),
            "unread_count": folder.get("unread_count", 0),
            "is_favorite": bool(folder.get("is_favorite")),
            "color": folder.get("color"),
            "has_subfolders": bool(kids),
        }
        entries.append(entry)
        if not kids:
            return
        opened = include_subfolders or int(folder["id"]) in expanded or (folders.is_top_system(folder))
        if opened:
            for kid in kids:
                add(kid, depth + 1)
        else:
            entry["subfolders_collapsed"] = True
            collapsed.append(folders.path(folder))

    roots = [f for f in folders.rows if f.get("parent_id") is None and f["slug"] != "deletions"]
    order = {slug: i for i, slug in enumerate(mailbox.SYSTEM_ORDER)}
    system = sorted((f for f in roots if f["folder_type"] == "system"), key=lambda f: order.get(f["slug"], 99))
    user = sorted((f for f in roots if f["folder_type"] != "system"), key=lambda f: (f.get("sort_order") or 0, f["id"]))
    for folder in system + user:
        add(folder, 0)
    deletions = folders.by_slug.get("deletions")
    if deletions is not None:
        for entry in entries:
            if entry["slug"] == "trash":
                entry["recoverable_items"] = deletions.get("total_count", 0)
    return entries, collapsed


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Check Backend Connection"))
    def check_backend_connection() -> dict[str, Any]:
        """Check that the Outlook backend answers, and who the mailbox belongs to.

        Returns the backend's health status, the workspace's current time and the signed-in user.
        """
        health = client.get("/api/health") or {}
        owner = mailbox.me()
        return {
            "backend": "the Outlook backend",
            "status": health.get("status"),
            "database": health.get("database"),
            "current_time": health.get("timestamp"),
            "user": {"user_id": owner.get("id"), "name": owner.get("name"), "email": owner.get("email")},
        }

    @mcp.tool(annotations=read_only("Get Profile"))
    def get_profile() -> dict[str, Any]:
        """Who this mailbox belongs to, and the workspace's current date and time.

        The workspace runs on its own clock, which is not the terminal's: current_time / current_date
        here are "now" for everything in this app (snooze presets, what "today" means in a task).
        Everything this server does is done as this user; no tool lets you act as someone else.
        """
        owner = mailbox.me()
        now = clock.backend_now()
        return {
            "user_id": owner.get("id"),
            "name": owner.get("name"),
            "email": owner.get("email"),
            "current_time": clock.describe(now),
            "current_date": now.date().isoformat(),
        }

    @mcp.tool(annotations=read_only("List Folders"))
    def list_folders(expand: list[str] | None = None, include_subfolders: bool = False) -> dict[str, Any]:
        """The folder pane: every mail folder with its item and unread counts.

        System folders come first in the pane's order (Inbox, Drafts, Sent Items, Deleted Items,
        Junk Email, Archive, Snoozed), then your own folders. As in the pane, a system folder's
        subfolders are shown (e.g. Inbox/AVA Invoices) while the subfolders of your own folders
        start collapsed: such a folder has subfolders_collapsed=true.

        Args:
            expand: folders (id, name or path) whose subfolders to show - the click on the folder's arrow.
            include_subfolders: show every folder at every depth.

        Each folder: folder_id, name, slug, path, folder_type (system / user), parent_id, depth,
        total_count, unread_count, is_favorite, color, has_subfolders. Deleted Items also reports
        recoverable_items: messages deleted from it that can still be recovered (the Deletions bin,
        list_messages(folder='deletions')).
        """
        folders = Folders()
        entries, collapsed = folder_tree(folders, list(expand or []), include_subfolders)
        result: dict[str, Any] = {"folders": entries, "count": len(entries)}
        favorites = [e["path"] for e in entries if e["is_favorite"]]
        result["favorites"] = favorites
        if collapsed:
            result["subfolders_collapsed_under"] = collapsed
            result["note"] = "Subfolders of these folders are not listed; pass expand=[...] or include_subfolders=true."
        return result

    @mcp.tool(annotations=read_only("List Messages"))
    def list_messages(
        folder: str | None = None,
        category: str | None = None,
        filter: ListFilter | None = None,  # noqa: A002 - the list's own word for it
        inbox_tab: Literal["focused", "other"] = "focused",
        page: int = 1,
        page_size: int = 25,
        detail: Literal["compact", "full"] = "compact",
    ) -> dict[str, Any]:
        """List the messages of a folder (or of a category), newest first, as the message list shows them.

        Pinned messages come first, as in the list. Sent Items shows one row per conversation (its
        latest sent message). The Inbox has the Focused / Other tabs (inbox_tab).

        Args:
            folder: folder id, slug, name or path - e.g. 'inbox', 'Sent Items', 'Inbox/AVA Invoices',
                'snoozed', 'trash' (Deleted Items), 'deletions' (items deleted from Deleted Items).
            category: list every message carrying this category (id or name) instead of a folder -
                the category's entry in the folder pane.
            filter: the list's Filter menu - unread, flagged, has_files, to_me, mentions_me,
                high_importance. Not combined with category.
            inbox_tab: for the Inbox only: focused (default) or other.
            page, page_size: paging (page_size 1-100).
            detail: compact (what a line of the list shows) or full (recipients, attachments, flags).

        Returns total, has_more, next_page and the rows; each row has message_id and thread_id.
        Read a message with get_message, its whole conversation with get_conversation.
        """
        skip, limit = _page(page, page_size)
        folders = Folders()
        if category is not None and folder is not None:
            raise ToolError("Give folder or category, not both.")
        if category is not None:
            if filter is not None:
                raise ToolError("The category view has no Filter menu; leave 'filter' out.")
            cat = mailbox.resolve_category(category)
            data = client.get("/api/messages/search", params={"category_id": cat["id"], "skip": skip, "limit": limit})
            items = data.get("items") or []
            return {
                "category": {"category_id": cat["id"], "name": cat["name"]},
                **_paging(int(data.get("total") or 0), page, page_size, len(items)),
                "messages": [message_row(i, None, detail) for i in items],
            }
        if folder is None:
            raise ToolError("Name a folder (e.g. 'inbox') or a category.")
        target = folders.resolve(folder)
        params: dict[str, Any] = {"folder_id": target["id"], "skip": skip, "limit": limit}
        if filter is not None:
            if filter == "unread":
                params["is_read"] = "false"
            elif filter == "flagged":
                params["is_flagged"] = "true"
            elif filter == "has_files":
                params["has_attachments"] = "true"
            elif filter == "high_importance":
                params["importance"] = "high"
            else:
                owner = mailbox.me()
                params[_FILTER_PARAMS[filter]] = owner.get("email") if filter == "to_me" else owner.get("name")
        if target["slug"] == "inbox":
            params["inbox_view"] = inbox_tab
        data = client.get("/api/messages", params=params)
        items = data.get("items") or []
        result: dict[str, Any] = {"folder": folders.ref(target["id"])}
        if target["slug"] == "inbox":
            result["inbox_tab"] = inbox_tab
        if filter:
            result["filter"] = filter
        result.update(_paging(int(data.get("total") or 0), page, page_size, len(items)))
        result["messages"] = [message_row(i, folders, detail) for i in items]
        if target["slug"] == "sent":
            result["note"] = "Sent Items lists one row per conversation (its latest sent message); get_conversation shows the rest."
        return result

    @mcp.tool(annotations=read_only("Search Messages"))
    def search_messages(
        query: str | None = None,
        from_address: str | None = None,
        to_address: str | None = None,
        cc_address: str | None = None,
        subject: str | None = None,
        people: str | None = None,
        folder: str | None = None,
        category: str | None = None,
        received_from: str | None = None,
        received_to: str | None = None,
        is_read: bool | None = None,
        has_attachments: bool | None = None,
        page: int = 1,
        page_size: int = 25,
        detail: Literal["compact", "full"] = "compact",
    ) -> dict[str, Any]:
        """Search the mailbox the way the search box and its filters do. Newest first.

        query: words to look for. EVERY word must appear (there is no OR), each anywhere in the
        subject, the body, or the sender's name or address; parts of words match ('invoic' finds
        'invoices'). The other arguments are the search filters:

        Args:
            query: the words typed in the search box (optional when a filter is given).
            from_address: sender address(es), comma-separated, exact addresses.
            to_address / cc_address: recipient address(es) on the To / Cc line, comma-separated.
            subject: text the subject contains.
            people: part of the sender's name or address (the People tab).
            folder: search only this folder (id, name or path); default all folders.
            category: only messages with this category (id or name).
            received_from / received_to: dates YYYY-MM-DD (inclusive) for when the message was sent.
            is_read: only read (true) or unread (false) messages.
            has_attachments: only messages with (true) or without (false) files.
            page, page_size, detail: as in list_messages.

        A search by query scans every message body and can take the app two to three minutes;
        from_address / subject / folder narrow it and are much faster. Searching does not save the
        query to the recent searches (save_recent_search does, as pressing Enter in the box does).
        """
        skip, limit = _page(page, page_size)
        for argument, value in (("received_from", received_from), ("received_to", received_to)):
            if value is not None:
                try:
                    date.fromisoformat(value.strip())
                except ValueError as exc:
                    raise ToolError(f"Argument '{argument}' must be a date YYYY-MM-DD; got '{value}'.") from exc
        params: dict[str, Any] = {
            "q": (query or "").strip() or None,
            "from": from_address.strip() if from_address else None,
            "to": to_address.strip() if to_address else None,
            "cc": cc_address.strip() if cc_address else None,
            "subject": subject.strip() if subject else None,
            "sender_q": people.strip() if people else None,
            "date_from": received_from.strip() if received_from else None,
            "date_to": received_to.strip() if received_to else None,
            "is_read": None if is_read is None else str(is_read).lower(),
            "has_attachments": None if has_attachments is None else str(has_attachments).lower(),
        }
        folders = Folders()
        scope = None
        if folder is not None:
            scope = folders.resolve(folder)
            params["folder_id"] = scope["id"]
        if category is not None:
            cat = mailbox.resolve_category(category)
            params["category_id"] = cat["id"]
        if not any(v is not None for v in params.values()):
            raise ToolError("Give a query or at least one filter (from_address, subject, folder, ...).")
        params.update({"skip": skip, "limit": limit})
        data = client.get("/api/messages/search", params=params)
        items = data.get("items") or []
        result: dict[str, Any] = {"searched": {k: v for k, v in params.items() if v is not None and k not in ("skip", "limit")}}
        if scope is not None:
            result["folder"] = folders.ref(scope["id"])
        result.update(_paging(int(data.get("total") or 0), page, page_size, len(items)))
        result["messages"] = [message_row(i, None, detail) for i in items]
        words = (query or "").split()
        if any(w.lower() == "or" for w in words) and len(words) > 1:
            result["note"] = (
                "The app's search has no OR: 'or' is just one more word every result must contain. "
                "Search each alternative on its own."
            )
        return result

    @mcp.tool(annotations=read_only("Get Message"))
    def get_message(
        message_id: int,
        body_format: Literal["text", "html", "none"] = "text",
        max_body_chars: int = 20000,
    ) -> dict[str, Any]:
        """Read one message as the reading pane shows it: sender, recipients, date, flags,
        categories, folder, attachments (ids for get_attachment) and the body.

        Reading does not mark the message as read (mark_as_read does).

        Args:
            message_id: from list_messages, search_messages or get_conversation.
            body_format: text (readable text; tables as 'a | b' rows, quotes as '> '), html (as stored) or none.
            max_body_chars: cut the body after this many characters (body_truncated tells).
        """
        if max_body_chars < 1:
            raise ToolError("Argument 'max_body_chars' must be 1 or more.")
        message = mailbox.load_message(message_id)
        return message_view(message, Folders(), body_format, max_body_chars)

    @mcp.tool(annotations=read_only("Get Conversation"))
    def get_conversation(
        thread_id: int | None = None,
        message_id: int | None = None,
        body_format: Literal["text", "html", "none"] = "text",
        max_body_chars: int = 6000,
    ) -> dict[str, Any]:
        """Read a whole conversation: every message of the thread, oldest first, in whatever folder
        each one is (Inbox, Sent Items, Deleted Items, a draft ...), as the reading pane's
        conversation view lists them.

        Args:
            thread_id: the conversation (thread_id of any list row or message), or
            message_id: any message of it.
            body_format: text, html or none.
            max_body_chars: per message.
        """
        if thread_id is None and message_id is None:
            raise ToolError("Give thread_id or message_id.")
        if thread_id is None:
            thread_id = int(mailbox.load_message(int(message_id))["thread_id"])  # type: ignore[arg-type]
        messages = mailbox.load_thread(int(thread_id))
        if not messages:
            raise ToolError(f"No conversation with thread_id {thread_id}.")
        if message_id is not None and all(int(m["id"]) != int(message_id) for m in messages):
            raise ToolError(f"Message {message_id} is not part of conversation {thread_id}.")
        folders = Folders()
        return {
            "thread_id": int(thread_id),
            "subject": messages[0].get("subject"),
            "message_count": len(messages),
            "messages": [message_view(m, folders, body_format, max_body_chars) for m in messages],
        }

    @mcp.tool(annotations=read_only("Search Contacts"))
    def search_contacts(query: str = "", limit: int = 10) -> dict[str, Any]:
        """Find people by part of their name or address, as the recipient box's suggestions do.

        The suggestions come from everyone who has written to this mailbox and everyone it has
        written to. limit: 1-50.
        """
        if not 1 <= limit <= 50:
            raise ToolError("Argument 'limit' must be between 1 and 50.")
        data = client.get("/api/search/suggestions", params={"q": query.strip() or None, "limit": limit})
        contacts = [{"name": c.get("name"), "email": c.get("email")} for c in (data or {}).get("contacts") or []]
        return {"query": query, "contacts": contacts, "count": len(contacts)}

    @mcp.tool(annotations=read_only("List Recent Searches"))
    def list_recent_searches(limit: int = 5) -> dict[str, Any]:
        """The recent searches the search box offers when it is opened (newest first).

        limit: 1-20 (the box shows 5; the app keeps the last 20).
        """
        if not 1 <= limit <= 20:
            raise ToolError("Argument 'limit' must be between 1 and 20.")
        data = client.get("/api/search/recent", params={"limit": limit})
        items = [{"search_id": i["id"], "query": i["query"], "searched_at": i.get("searched_at")}
                 for i in (data or {}).get("items") or []]
        return {"recent_searches": items, "count": len(items)}

