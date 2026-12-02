"""Shared pieces for the tool modules: annotations and result shaping."""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from outlook_mcp.htmltext import html_to_text
from outlook_mcp.mailbox import Folders

__all__ = ["additive", "address", "clip", "message_row", "message_view", "mutating", "read_only", "html_to_text"]


def read_only(title: str) -> ToolAnnotations:
    """Annotation for a tool that only retrieves information."""
    return ToolAnnotations(title=title, readOnlyHint=True)


def additive(title: str) -> ToolAnnotations:
    """Annotation for a write that only inserts new rows."""
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=False, openWorldHint=False)


def mutating(title: str) -> ToolAnnotations:
    """Annotation for a write that changes, moves or deletes existing data."""
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=True, openWorldHint=False)


def clip(text: str, limit: int) -> tuple[str, bool]:
    if limit and len(text) > limit:
        return text[:limit], True
    return text, False


def address(person: dict[str, Any] | None) -> str:
    """``Name <email>``, or the bare address when there is no other name."""
    if not person:
        return ""
    name, email = (person.get("name") or "").strip(), (person.get("email") or "").strip()
    return f"{name} <{email}>" if name and name.lower() != email.lower() else email


def recipients_by_type(message: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"to": [], "cc": [], "bcc": []}
    for r in message.get("recipients") or []:
        out.setdefault(str(r.get("type") or "to"), []).append(address(r))
    return out


def attachment_views(message: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"attachment_id": a["id"], "filename": a["filename"], "mime_type": a["content_type"], "size": a["size_bytes"]}
        for a in message.get("attachments") or []
    ]


def category_names(message: dict[str, Any]) -> list[str]:
    return [str(c.get("name")) for c in message.get("categories") or []]


def message_row(item: dict[str, Any], folders: Folders | None, detail: str = "full") -> dict[str, Any]:
    """One line of the message list (``GET /api/messages`` / ``/search`` item).

    ``compact`` keeps what a line of the list shows; ``full`` adds recipients, attachments and
    the remaining flags.
    """
    folder_id = item.get("folder_id")
    row: dict[str, Any] = {
        "message_id": item["id"],
        "thread_id": item.get("thread_id"),
        "subject": item.get("subject") or "",
        "from": address(item.get("sender")),
        "sent_at": item.get("sent_at"),
    }
    snippet = item.get("snippet") or ""
    if detail == "compact":
        row["snippet"] = snippet[:100]
        if not item.get("is_read"):
            row["is_read"] = False
        for flag in ("is_flagged", "is_pinned", "has_attachments"):
            if item.get(flag):
                row[flag] = True
        if item.get("importance") and item.get("importance") != "normal":
            row["importance"] = item["importance"]
        cats = category_names(item)
        if cats:
            row["categories"] = cats
        if item.get("snoozed_until"):
            row["snoozed_until"] = item["snoozed_until"]
        if folder_id is not None and folders is not None:
            row["folder"] = folders.path(folders.by_id[folder_id]) if folder_id in folders.by_id else folder_id
        elif item.get("folder_name"):
            row["folder"] = item["folder_name"]
        return row
    rec = recipients_by_type(item)
    row.update({
        "to": rec["to"],
        "cc": rec["cc"],
        "snippet": snippet,
        "is_read": bool(item.get("is_read")),
        "is_flagged": bool(item.get("is_flagged")),
        "is_pinned": bool(item.get("is_pinned")),
        "importance": item.get("importance"),
        "categories": category_names(item),
        "has_attachments": bool(item.get("has_attachments")),
    })
    if rec["bcc"]:
        row["bcc"] = rec["bcc"]
    if "attachments" in item:
        row["attachments"] = attachment_views(item)
    if item.get("message_type") and item.get("message_type") != "new":
        row["message_type"] = item["message_type"]
    if item.get("snoozed_until"):
        row["snoozed_until"] = item["snoozed_until"]
    if folders is not None and folder_id is not None:
        row["folder"] = folders.ref(folder_id)
    elif item.get("folder_name"):
        row["folder"] = {"name": item["folder_name"]}
    return row


def message_view(
    message: dict[str, Any],
    folders: Folders | None,
    body_format: str = "text",
    max_body_chars: int = 20000,
) -> dict[str, Any]:
    """A message in full, as the reading pane shows it (``GET /api/messages/{id}`` shape)."""
    rec = recipients_by_type(message)
    view: dict[str, Any] = {
        "message_id": message["id"],
        "thread_id": message.get("thread_id"),
        "subject": message.get("subject") or "",
        "from": address(message.get("sender")),
        "to": rec["to"],
        "cc": rec["cc"],
        "bcc": rec["bcc"],
        "sent_at": message.get("sent_at"),
        "is_draft": bool(message.get("is_draft")),
        "is_read": bool(message.get("is_read")),
        "is_flagged": bool(message.get("is_flagged")),
        "is_pinned": bool(message.get("is_pinned")),
        "importance": message.get("importance"),
        "message_type": message.get("message_type"),
        "categories": [{"category_id": c["id"], "name": c["name"], "color": c.get("color")} for c in message.get("categories") or []],
        "attachments": attachment_views(message),
        "snoozed_until": message.get("snoozed_until"),
        "folder": folders.ref(message.get("folder_id")) if folders is not None else message.get("folder_slug"),
    }
    if body_format == "none":
        return view
    raw = message.get("body_html") or ""
    if body_format == "html":
        body = raw or (message.get("body_text") or "")
    else:
        body = html_to_text(raw) if raw else (message.get("body_text") or "")
    full = len(body)
    body, truncated = clip(body, max_body_chars)
    view["body"] = body
    view["body_format"] = body_format
    if truncated:
        view["body_truncated"] = True
        view["body_total_chars"] = full
    return view
