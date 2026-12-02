"""Comment tools that mirror the Comment Sidebar actions (HTTP, same routes as the UI).

* list            -> ``GET /api/comments/document/{id}``, as threads.  The editor shows the
  active (unresolved) threads beside the text; a resolved thread leaves nothing on the page
  and is listed only in the Comments pane.  The reading tools follow that: without an explicit
  option they ask the route for the active threads only (``include_resolved=false``, its own
  default), and the resolved ones are read with ``status='resolved'`` / ``'all'`` or
  ``include_resolved=true`` - the Comments pane.
* edit            -> ``PATCH /api/comments/{id}`` with ``{content}``
* resolve         -> ``POST /api/comments/{id}/resolve``
* unresolve       -> ``POST /api/comments/{id}/unresolve``
* delete          -> ``DELETE /api/comments/{id}``
* comment on text -> ``POST /api/comments`` with the ``position_data`` the editor builds for a
  text selection (the server's original ``create_comment`` only makes unanchored comments)

A comment is always written as the app's current user (``GET /api/health/config``).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from ..adapters import pm_render as R
from ..adapters import pm_schema as S
from ..adapters import pm_text as T
from ..adapters.doc_session import describe, ok, open_document, resolve_document, tool_errors
from ..adapters.pm_blocks import DocumentView, NodeRef
from ..adapters.pm_search import LOOKALIKES, not_found_hint
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)

# What a default reading call says about the threads it leaves out.  The sentence is the same
# for every document (it does not say whether a document has resolved threads).
ACTIVE_ONLY_NOTE = (
    "Active threads only - the comments the page shows beside the text. Resolved threads are listed in the "
    "Comments pane: {how}."
)


def _check_id(comment_id: int) -> int:
    if isinstance(comment_id, bool) or not isinstance(comment_id, int) or comment_id <= 0:
        raise ValueError(f"comment_id={comment_id!r} must be a positive integer (see list_comments)")
    return comment_id


async def _require_comment(api: BackendAPI, comment_id: int) -> dict[str, Any]:
    comment = await api.get_comment(_check_id(comment_id))
    if comment is None:
        raise ValueError(f"Comment {comment_id} does not exist (see list_comments for valid ids)")
    return comment


def _brief(comment: dict[str, Any]) -> dict[str, Any]:
    return {
        "comment_id": comment.get("id"),
        "document_id": comment.get("document_id"),
        "user_id": comment.get("user_id"),
        "content": comment.get("content"),
        "is_resolved": bool(comment.get("is_resolved")),
        "parent_comment_id": comment.get("parent_comment_id"),
    }


def _listed(comment: dict[str, Any], names: dict[int, str], pages: list[R.EditorPage]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "comment_id": comment.get("id"),
        "user_id": comment.get("user_id"),
        "author": names.get(comment.get("user_id")),
        "content": comment.get("content"),
        "is_resolved": bool(comment.get("is_resolved")),
        "created_at": comment.get("created_at"),
        "updated_at": comment.get("updated_at"),
    }
    position = R.parse_position(comment.get("position_data"))
    if position:
        row["anchored_text"] = position.get("selectedText")
        if position.get("pageIndex") is not None:
            row["page"] = int(position["pageIndex"]) + 1
        anchor = R.locate_anchor(pages, position, comment.get("block_id"))
        if anchor is not None:
            row["anchor"] = anchor
            if row.get("anchored_text") is None and anchor.get("text_in_range"):
                row["anchored_text"] = anchor["text_in_range"]
    mentions = [m.get("entity_id") for m in comment.get("mentions") or [] if m.get("entity_type") == "user"]
    if mentions:
        row["mentioned_user_ids"] = mentions
    return row


async def load_threads(
    api: BackendAPI,
    filename: str,
    *,
    view: DocumentView | None = None,
    document: dict[str, Any] | None = None,
    include_resolved: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The comment threads of a document, oldest first.

    With ``include_resolved=False`` only the active threads are asked of the backend (the
    ones the page shows beside the text); the resolved ones are then never fetched.
    Each thread says who wrote it, whether it is resolved, the text it is attached to and
    where that text is now (``anchor``: page, ``paragraph_index``, ``from`` / ``to``).
    """
    if document is None:
        document = await resolve_document(api, filename, allow_deleted=True)
    comments = await api.list_comments(document["id"], include_resolved=include_resolved)
    if not comments:
        return document, []
    if view is None:
        view = DocumentView(document, await api.get_blocks(document["id"]))
    pages = R.editor_pages(view)
    names = {u.get("id"): u.get("name") for u in await api.list_users()}
    comments.sort(key=lambda c: c.get("id") or 0)
    by_id = {c.get("id"): c for c in comments}
    threads: list[dict[str, Any]] = []
    index: dict[int, dict[str, Any]] = {}
    for comment in comments:
        parent = comment.get("parent_comment_id")
        if parent is None or parent not in by_id:
            thread = _listed(comment, names, pages)
            thread["replies"] = []
            index[comment.get("id")] = thread
            threads.append(thread)
    for comment in comments:
        parent = comment.get("parent_comment_id")
        if parent is not None and parent in index:
            reply = _listed(comment, names, pages)
            reply["parent_comment_id"] = parent
            index[parent]["replies"].append(reply)
    return document, threads


_STATUS_WORDS = {
    "open": "open", "active": "open", "unresolved": "open", "active only": "open", "active_only": "open",
    "resolved": "resolved", "resolved only": "resolved", "resolved_only": "resolved", "closed": "resolved",
    "all": "all", "any": "all", "both": "all",
}


def beside_text(threads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Active threads in the short form ``get_document_text`` shows next to the text:
    who wrote what on which passage, and the replies."""
    rows: list[dict[str, Any]] = []
    for thread in threads:
        if thread.get("is_resolved"):
            continue
        row: dict[str, Any] = {
            "comment_id": thread.get("comment_id"),
            "author": thread.get("author"),
            "content": thread.get("content"),
            "created_at": thread.get("created_at"),
        }
        if thread.get("anchored_text") is not None:
            row["anchored_text"] = thread["anchored_text"]
        anchor = thread.get("anchor") or {}
        if anchor.get("paragraph_index") is not None:
            row["paragraph_index"] = anchor["paragraph_index"]
        if thread.get("replies"):
            row["replies"] = [
                {"comment_id": r.get("comment_id"), "author": r.get("author"), "content": r.get("content"),
                 "created_at": r.get("created_at")}
                for r in thread["replies"]
            ]
        rows.append(row)
    return rows


async def active_thread_blocks(
    api: BackendAPI, document: dict[str, Any], view: DocumentView
) -> tuple[list[int], dict[int, list[int]]]:
    """Where the page shows comments beside the text.

    Returns the ids of the active threads and, per top-level block (``paragraph_index``), the
    ids of the threads attached to text in it.  Only the active threads are asked of the backend.
    """
    comments = await api.list_comments(document["id"], include_resolved=False)
    roots = sorted((c for c in comments if c.get("parent_comment_id") is None), key=lambda c: c.get("id") or 0)
    by_block: dict[int, list[int]] = {}
    if roots:
        pages = R.editor_pages(view)
        for comment in roots:
            position = R.parse_position(comment.get("position_data"))
            anchor = R.locate_anchor(pages, position, comment.get("block_id")) if position else None
            if anchor is not None and anchor.get("paragraph_index") is not None:
                by_block.setdefault(anchor["paragraph_index"], []).append(comment.get("id"))
    return [c.get("id") for c in roots], by_block


@tool_errors
async def list_comments(filename: str, status: str = "open", text_contains: str | None = None) -> str:
    wanted = _STATUS_WORDS.get((status or "open").strip().lower())
    if wanted is None:
        raise ValueError(
            f"status={status!r} must be 'open' (active threads, shown beside the text), 'resolved' or 'all'"
        )
    async with BackendAPI() as api:
        # 'open' asks the backend for the active threads only; the pane views load every thread
        document, threads = await load_threads(api, filename, include_resolved=wanted != "open")
    open_total = sum(1 for t in threads if not t["is_resolved"])
    resolved_total = len(threads) - open_total
    if wanted != "all":
        threads = [t for t in threads if t["is_resolved"] == (wanted == "resolved")]
    if text_contains:
        needle = text_contains.strip().lower()

        def hit(entry: dict[str, Any]) -> bool:
            return needle in (entry.get("content") or "").lower() or needle in (entry.get("anchored_text") or "").lower()

        threads = [t for t in threads if hit(t) or any(hit(r) for r in t["replies"])]
    total = len(threads) + sum(len(t["replies"]) for t in threads)
    shown = {"open": "active", "resolved": "resolved", "all": ""}[wanted]
    data: dict[str, Any] = {
        "status": wanted,
        "thread_count": len(threads),
        "comment_count": total,
        "open_threads_in_document": open_total,
    }
    if wanted == "open":
        data["note"] = ACTIVE_ONLY_NOTE.format(how="status='resolved' (its 'Resolved only' filter) or status='all'")
    else:
        data["resolved_threads_in_document"] = resolved_total
    return ok(
        f"{len(threads)} {shown + ' ' if shown else ''}comment thread(s), {total} comment(s) in all",
        **describe(document),
        **data,
        comments=threads,
    )


@tool_errors
async def edit_comment(comment_id: int, new_content: str) -> str:
    if not isinstance(new_content, str) or not new_content.strip():
        raise ValueError("new_content must not be empty")
    async with BackendAPI() as api:
        before = await _require_comment(api, comment_id)
        updated = await api.update_comment(comment_id, {"content": new_content})
    return ok(f"Comment {comment_id} updated", **_brief(updated), previous_content=before.get("content"))


@tool_errors
async def resolve_comment(comment_id: int) -> str:
    async with BackendAPI() as api:
        before = await _require_comment(api, comment_id)
        reply_ids = [reply.get("id") for reply in before.get("replies") or []]
        updated = await api.resolve_comment(comment_id)
    return ok(
        f"Comment {comment_id} resolved",
        **_brief(updated),
        was_resolved=bool(before.get("is_resolved")),
        replies_also_resolved=reply_ids,
    )


@tool_errors
async def unresolve_comment(comment_id: int) -> str:
    async with BackendAPI() as api:
        before = await _require_comment(api, comment_id)
        updated = await api.unresolve_comment(comment_id)
    return ok(f"Comment {comment_id} re-opened", **_brief(updated), was_resolved=bool(before.get("is_resolved")))


@tool_errors
async def delete_comment(comment_id: int) -> str:
    async with BackendAPI() as api:
        before = await _require_comment(api, comment_id)
        reply_ids = [reply.get("id") for reply in before.get("replies") or []]
        is_thread_root = before.get("parent_comment_id") is None
        await api.delete_comment(comment_id)
    deleted = [comment_id] + (reply_ids if is_thread_root else [])
    return ok(
        f"Comment {comment_id} deleted" + (f" with {len(reply_ids)} repl(ies)" if is_thread_root and reply_ids else ""),
        comment_id=comment_id,
        document_id=before.get("document_id"),
        deleted_comment_ids=deleted,
    )


# ---------------------------------------------------------------------------
# comment anchored to a text selection
# ---------------------------------------------------------------------------

def _editor_page(view: DocumentView, ref: NodeRef) -> tuple[str, int, int]:
    """Locate the editor page a textblock is rendered on.

    The editor opens one TipTap instance per page: every page block, further split at top-level
    ``pageBreak`` nodes (``blocksToPages`` in ``lib/TiptapEditor.tsx``).  Returns the page id
    (``page-doc{doc}-{block}-{blockIndex}-{pageInBlock}``), the page's index among all pages
    and the ProseMirror position at which that page's content starts inside the block.
    """
    def page_count(page_content: list[dict[str, Any]]) -> int:
        return 1 + sum(1 for node in page_content if node.get("type") == "pageBreak")

    top = ref
    while top.parent is not None:
        top = top.parent
    page = ref.page
    segment = 0
    segment_start = 0
    pos = 0
    for node in page.content[:top.index]:
        pos += S.node_size(node)
        if node.get("type") == "pageBreak":
            segment += 1
            segment_start = pos
    pages_before = sum(page_count(other.content) for other in view.pages[:page.page_index])
    page_id = f"page-doc{view.document['id']}-{page.block_id}-{page.page_index}-{segment}"
    return page_id, pages_before + segment, segment_start


_LOOKALIKES = LOOKALIKES  # curly quotes, dashes, hard spaces an agent retypes differently


def _find_passage(
    view: DocumentView, selected_text: str, match_case: bool, paragraph_index: int | None
) -> list[tuple[NodeRef, int, int]]:
    """Occurrences of a passage: exact first, then ignoring quote / dash / space look-alikes."""
    matches = view.find_occurrences(selected_text, match_case=match_case, paragraph_index=paragraph_index)
    if matches:
        return matches
    needle = selected_text.translate(_LOOKALIKES)
    root = view.top_ref(paragraph_index) if paragraph_index is not None else None
    out: list[tuple[NodeRef, int, int]] = []
    for ref in view.textblocks(root):
        text = T.visible_text(ref.node).translate(_LOOKALIKES)  # one character for one: offsets are unchanged
        for start, end in T.find_matches(text, needle, match_case, False):
            out.append((ref, start, end))
    return out


@tool_errors
async def add_comment_on_text(
    filename: str,
    selected_text: str | None,
    comment: str,
    occurrence_index: int = 0,
    match_case: bool = True,
    mentioned_user_ids: list[int] | None = None,
    paragraph_index: int | None = None,
) -> str:
    if not isinstance(comment, str) or not comment.strip():
        raise ValueError("comment must not be empty")
    if (selected_text is None or selected_text == "") and paragraph_index is None:
        raise ValueError(
            "Say what the comment is attached to: pass selected_text (the exact passage) or paragraph_index "
            "(to attach it to the whole text of that block)"
        )
    async with BackendAPI() as api:
        document, view = await open_document(api, filename)
        if selected_text:
            matches = _find_passage(view, selected_text, match_case, paragraph_index)
            if not matches:
                scope = f" inside block {paragraph_index}" if paragraph_index is not None else ""
                raise ValueError(
                    f"selected_text={selected_text!r} was not found inside a single paragraph of the document{scope}. "
                    "A comment anchors to text within one paragraph (a heading, list item or table cell counts as "
                    "one); check the wording with get_document_text or find_text_in_document."
                    + not_found_hint(view, selected_text, match_case=match_case, paragraph_index=paragraph_index)
                )
        else:
            blocks = [r for r in view.select_textblocks(paragraph_index=paragraph_index) if T.visible_text(r.node)]
            if not blocks:
                raise ValueError(f"Block {paragraph_index} has no text to attach a comment to")
            matches = [(blocks[0], 0, len(T.visible_text(blocks[0].node)))]
        if isinstance(occurrence_index, bool) or not isinstance(occurrence_index, int) or not (0 <= occurrence_index < len(matches)):
            raise ValueError(
                f"occurrence_index={occurrence_index!r} is out of range: the text occurs {len(matches)} time(s) "
                f"(valid 0-{len(matches) - 1})"
            )
        ref, start, end = matches[occurrence_index]
        page_id, page_index, segment_start = _editor_page(view, ref)
        base = ref.content_start - segment_start
        range_from = base + T.pm_offset(ref.node, start, "start")
        range_to = base + T.pm_offset(ref.node, end, "end")
        position = {
            "from": range_from,
            "to": range_to,
            "start": range_from,
            "end": range_to,
            "rangeStart": range_from,
            "rangeEnd": range_to,
            "selectedText": T.visible_text(ref.node)[start:end],
            "lineEnd": base + T.content_size(ref.node),
            "pageId": page_id,
            "pageIndex": page_index,
        }
        mentions = list(mentioned_user_ids or [])
        for mentioned in mentions:
            if isinstance(mentioned, bool) or not isinstance(mentioned, int) or await api.get_user(mentioned) is None:
                raise ValueError(f"mentioned_user_ids contains {mentioned!r}, which is not an existing user (see list_users)")
        # a page that exists only in the editor so far must be stored before a comment can point at it
        if ref.page.block_id is None:
            raise ValueError("The document has no content yet; write the text first, then comment on it")
        author = await api.get_default_user_id()
        created = await api.create_comment({
            "document_id": document["id"],
            "user_id": author,
            "content": comment,
            "position_data": json.dumps(position, ensure_ascii=False),
            # the page block the passage is in, as every anchored comment shipped with the app
            # carries it (the editor itself leaves block_id empty and relies on pageId)
            "block_id": ref.page.block_id,
            "parent_comment_id": None,
            "mentioned_user_ids": mentions,
        })
    return ok(
        f"Comment {created['id']} added on {position['selectedText']!r}",
        comment_id=created["id"],
        **describe(document),
        user_id=created.get("user_id"),
        paragraph_index=ref.top_index,
        block_id=created.get("block_id"),
        position=position,
        occurrences_found=len(matches),
    )
