"""The server's original comment tools, over the routes the Comment Sidebar uses.

* ``create_comment``   -> ``POST /api/comments`` (a comment on the document as a whole)
* ``reply_to_comment`` -> ``POST /api/comments`` with ``parent_comment_id``
* ``get_all_comments`` / ``get_comments_by_author`` / ``get_comments_for_paragraph``
  -> ``GET /api/comments/document/{id}``: the active threads (what the page shows beside the
  text) unless ``include_resolved`` is true, which loads what the Comments pane lists

A comment is always written as the app's current user (``GET /api/health/config``); no tool
takes an author.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_render as R
from ..adapters.doc_session import describe, ok, open_document, resolve_document, tool_errors
from ..client.backend_api import BackendAPI
from .comment_admin_tools import ACTIVE_ONLY_NOTE, load_threads

_RESOLVED_HOW = "include_resolved=true, or list_comments with status='resolved' / 'all'"

logger = logging.getLogger(__name__)


def _comment_id(value: Any) -> int:
    text = str(value).strip()
    if text.lower().startswith("comment-"):
        text = text[8:]
    if not text.isdigit() or int(text) <= 0:
        raise ValueError(f"comment_id={value!r} must be the id of an existing comment (see list_comments)")
    return int(text)


@tool_errors
async def create_new_comment(document_name_or_id: str, newComment: str) -> str:
    if not isinstance(newComment, str) or not newComment.strip():
        raise ValueError("newComment must not be empty")
    async with BackendAPI() as api:
        document = await resolve_document(api, document_name_or_id)
        author = await api.get_default_user_id()
        comment = await api.create_comment({
            "document_id": document["id"],
            "user_id": author,
            "content": newComment,
            "position_data": None,
            "parent_comment_id": None,
            "mentioned_user_ids": [],
        })
    return ok(
        f"Comment created successfully on document {document['id']} (not attached to any text)",
        comment_id=comment["id"],
        **describe(document),
        user_id=comment.get("user_id"),
        anchored=False,
    )


@tool_errors
async def reply_to_comment(comment_id: str, document_name_or_id: str, newComment: str) -> str:
    if not isinstance(newComment, str) or not newComment.strip():
        raise ValueError("newComment must not be empty")
    parent_id = _comment_id(comment_id)
    async with BackendAPI() as api:
        parent = await api.get_comment(parent_id)
        if parent is None:
            raise ValueError(f"Comment {parent_id} does not exist (see list_comments for valid ids)")
        document = await resolve_document(api, document_name_or_id, allow_deleted=True)
        if parent.get("document_id") != document["id"]:
            raise ValueError(
                f"Comment {parent_id} belongs to document {parent.get('document_id')}, not to document "
                f"{document['id']} ({document.get('title')!r})"
            )
        # the sidebar keeps threads one level deep: a reply to a reply joins the same thread
        thread_id = parent.get("parent_comment_id") or parent_id
        author = await api.get_default_user_id()
        reply = await api.create_comment({
            "document_id": document["id"],
            "user_id": author,
            "content": newComment,
            "parent_comment_id": thread_id,
            "position_data": None,
            "mentioned_user_ids": [],
        })
    return ok(
        "Reply created successfully",
        reply_id=reply["id"],
        comment_id=reply["id"],
        parent_comment_id=thread_id,
        **describe(document),
        user_id=reply.get("user_id"),
    )


def _legacy(entry: dict[str, Any]) -> dict[str, Any]:
    """A thread / reply from ``load_threads`` in the shape these tools have always returned."""
    row: dict[str, Any] = {
        "id": entry["comment_id"],
        "author": entry.get("author") or f"User {entry.get('user_id')}",
        "user_id": entry.get("user_id"),
        "content": entry.get("content"),
        "is_resolved": entry.get("is_resolved"),
        "created_at": entry.get("created_at"),
    }
    for key in ("anchored_text", "anchor", "mentioned_user_ids"):
        if entry.get(key) is not None:
            row[key] = entry[key]
    if entry.get("replies"):
        row["replies"] = [_legacy(reply) for reply in entry["replies"]]
    return row


@tool_errors
async def get_all_comments(filename: str, include_resolved: bool = False) -> str:
    async with BackendAPI() as api:
        document, threads = await load_threads(api, filename, include_resolved=bool(include_resolved))
    total = len(threads) + sum(len(t["replies"]) for t in threads)
    data: dict[str, Any] = {
        "comments": [_legacy(t) for t in threads],
        "total_comments": total,
        "top_level_count": len(threads),
        "open_count": sum(1 for t in threads if not t["is_resolved"]),
    }
    if include_resolved:
        data["resolved_count"] = sum(1 for t in threads if t["is_resolved"])
    else:
        data["note"] = ACTIVE_ONLY_NOTE.format(how=_RESOLVED_HOW)
    return ok(
        f"{len(threads)} {'' if include_resolved else 'active '}comment thread(s), {total} comment(s) in all",
        **describe(document),
        **data,
    )


@tool_errors
async def get_comments_by_author(filename: str, author: str, include_resolved: bool = False) -> str:
    wanted = str(author or "").strip()
    if not wanted:
        raise ValueError("author must be a user's name (or part of it) or a user id")
    async with BackendAPI() as api:
        document, threads = await load_threads(api, filename, include_resolved=bool(include_resolved))

    def by_author(entry: dict[str, Any]) -> bool:
        if wanted.isdigit():
            return entry.get("user_id") == int(wanted)
        return wanted.lower() in str(entry.get("author") or "").lower()

    rows = []
    for thread in threads:
        for entry in [thread] + thread["replies"]:
            if by_author(entry):
                row = _legacy({k: v for k, v in entry.items() if k != "replies"})
                if entry.get("parent_comment_id") is not None:
                    row["parent_comment_id"] = entry["parent_comment_id"]
                rows.append(row)
    extra = {} if include_resolved else {"note": ACTIVE_ONLY_NOTE.format(how=_RESOLVED_HOW)}
    return ok(
        f"{len(rows)} comment(s) by {wanted!r}" + ("" if include_resolved else " in active threads"),
        **describe(document), comments=rows, count=len(rows), **extra,
    )


@tool_errors
async def get_comments_for_paragraph(filename: str, paragraph_index: int, include_resolved: bool = False) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        ref = view.top_ref(paragraph_index)
        _document, threads = await load_threads(
            api, filename, view=view, document=document, include_resolved=bool(include_resolved)
        )
    rows = [_legacy(t) for t in threads if (t.get("anchor") or {}).get("paragraph_index") == paragraph_index]
    extra = {} if include_resolved else {"note": ACTIVE_ONLY_NOTE.format(how=_RESOLVED_HOW)}
    return ok(
        f"{len(rows)} {'' if include_resolved else 'active '}comment thread(s) attached to text in block {paragraph_index}",
        **describe(document),
        paragraph_index=paragraph_index,
        block_type=ref.type,
        paragraph_text=R.block_text(ref.node)[:200],
        comments=rows,
        count=len(rows),
        **extra,
    )
