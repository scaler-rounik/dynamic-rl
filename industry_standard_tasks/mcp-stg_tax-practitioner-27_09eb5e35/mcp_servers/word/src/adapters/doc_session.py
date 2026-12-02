"""Shared plumbing for the HTTP-based tools: resolve a document, load its pages, save changes.

The tools built on this go through the backend routes the editor UI calls
(``PATCH /api/blocks/{id}``, ``PATCH /api/documents/{id}/settings``, ...), so everything the
backend derives on those routes (content hashes, block versions, timestamps, the change log)
is produced exactly as for a UI edit.
"""

from __future__ import annotations

import functools
import json
import logging
from typing import Any, Awaitable, Callable

from fastmcp.exceptions import ToolError

from ..client.backend_api import BackendAPI, BackendError, title_fits_path
from ..config import settings
from .pm_blocks import EMPTY_PAGE_JSON, DocumentView

logger = logging.getLogger(__name__)


def ok(message: str, **data: Any) -> str:
    """Success payload in the JSON style the server's existing tools use."""
    payload: dict[str, Any] = {"success": True, "message": message}
    payload.update(data)
    return json.dumps(payload, indent=2, ensure_ascii=False)


def without_backend_address(text: str) -> str:
    """*text* with the address the server reaches the backend at replaced by "the Word backend".

    The client's own messages never contain it; this keeps it out of a message that quotes
    someone else's text (an unexpected exception, a backend detail).
    """
    base = settings.rl_backend_url.rstrip("/")
    for address in (base, base.partition("://")[2]):
        if address:
            text = text.replace(address, "the Word backend")
    return text.replace("RL_BACKEND_URL", "the Word backend's address")


def tool_errors(fn: Callable[..., Awaitable[str]]) -> Callable[..., Awaitable[str]]:
    """Turn expected failures into MCP tool errors with a message the agent can act on.

    ``ValueError`` (bad argument / nothing matched) and ``BackendError`` (the backend said no;
    its own message is passed through) become ``ToolError``.  Anything else is a bug: it is
    logged and reported as a short internal error instead of a traceback.  No message names
    the backend's address.
    """

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> str:
        try:
            return await fn(*args, **kwargs)
        except ToolError:
            raise
        except BackendError as exc:
            raise ToolError(without_backend_address(exc.message)) from exc
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - last line of defence
            logger.exception("Unexpected error in %s", fn.__name__)
            raise ToolError(
                without_backend_address(f"{fn.__name__} failed unexpectedly: {type(exc).__name__}: {exc}")
            ) from exc

    return wrapper


# ---------------------------------------------------------------------------
# document resolution
# ---------------------------------------------------------------------------

def _numeric_id(value: str) -> int | None:
    text = value.strip()
    if text.lower().endswith(".docx"):
        text = text[:-5]
    return int(text) if text.isdigit() else None


def doc_metadata(document: dict[str, Any]) -> dict[str, Any]:
    """Parsed ``documents.metadata`` (the API calls the field ``metadata`` or ``metadata_``)."""
    raw = document.get("metadata", document.get("metadata_"))
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def describe(document: dict[str, Any]) -> dict[str, Any]:
    return {"document_id": document.get("id"), "document_name": document.get("title")}


async def resolve_document(api: BackendAPI, filename: str, *, allow_deleted: bool = False) -> dict[str, Any]:
    """Find exactly one document for a ``filename`` argument.

    ``filename`` is a document id (``"42"``, ``"42.docx"``) or a document title (a trailing
    ``.docx`` is ignored; an exact match is tried first, then a case-insensitive one).
    A tool never fans out to several documents: an ambiguous title is an error that lists
    the candidate ids.
    """
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("filename must be a document id (e.g. '42') or a document title")
    raw = filename.strip()

    numeric = _numeric_id(raw)
    if numeric is not None:
        document = await api.get_document(numeric)
        if document is not None:
            if document.get("is_deleted") and not allow_deleted:
                raise ValueError(
                    f"Document {numeric} ({document.get('title')!r}) has been deleted and cannot be edited."
                )
            return document

    name = raw[:-5] if raw.lower().endswith(".docx") else raw
    candidates: list[dict[str, Any]] = []
    listed: list[dict[str, Any]] | None = None
    for title in dict.fromkeys([name, raw]):
        if not title_fits_path(title):
            # A title with '/', '%', '?', ... (or dots alone) would leave the by-name route once
            # nginx decodes it ('../../state' is /api/state): the same exact match, on the list.
            if listed is None:
                listed = await api.list_documents()
            candidates = [doc for doc in listed if doc.get("title") == title]
        else:
            try:
                candidates = await api.get_documents_by_name(title)
            except BackendError as exc:
                if exc.status != 404:
                    raise
                candidates = []
        if candidates:
            break
    if not candidates:
        wanted = {name.lower(), raw.lower()}
        if listed is None:
            listed = await api.list_documents()
        candidates = [doc for doc in listed if (doc.get("title") or "").strip().lower() in wanted]
        if not candidates:
            hint = f" (there is no document with id {numeric} either)" if numeric is not None else ""
            # the title must match as a whole; say which titles contain what was given
            key = name.lower()
            near = [doc for doc in listed if key and key in (doc.get("title") or "").lower()] if numeric is None else []
            close = ""
            if near:
                shown = "; ".join(f"{doc.get('id')}: {doc.get('title')}" for doc in near[:5])
                close = f" A title is matched as a whole; titles that contain it: {shown}."
            raise ValueError(
                f"No document found for filename={filename!r}{hint}.{close} Call list_documents to see ids and titles."
            )
    if len(candidates) > 1:
        ids = ", ".join(str(doc.get("id")) for doc in candidates)
        raise ValueError(
            f"{len(candidates)} documents are titled {candidates[0].get('title')!r} (ids: {ids}). "
            "Pass the document id as filename to pick one."
        )
    return candidates[0]


# ---------------------------------------------------------------------------
# page content
# ---------------------------------------------------------------------------

async def open_document(
    api: BackendAPI, filename: str, *, create_page: bool = True
) -> tuple[dict[str, Any], DocumentView]:
    """Resolve *filename* and load its page blocks as a :class:`DocumentView`.

    A document that has no page yet (freshly created, never opened in the editor) is shown by
    the editor as one empty page that exists only in the browser; the page block is created by
    the first save.  The view mirrors that: it gets one unsaved page holding an empty paragraph
    (``block_id`` is ``None``) and :func:`save_document` creates the block when - and only
    when - a tool changed it.  Nothing is written by opening a document, so a tool call that
    fails leaves no trace.  Read-only tools pass ``create_page=False`` and see no pages.
    """
    document = await resolve_document(api, filename)
    blocks = await api.get_blocks(document["id"])
    has_page = any(b.get("block_type") == "page" and not b.get("is_deleted") for b in blocks)
    if not has_page and create_page:
        blocks = list(blocks) + [{
            "id": None,
            "document_id": document["id"],
            "block_type": "page",
            "block_index": 0,
            "page_number": 1,
            "content": EMPTY_PAGE_JSON,
            "is_deleted": False,
        }]
    return document, DocumentView(document, blocks)


async def save_document(api: BackendAPI, view: DocumentView) -> list[int]:
    """Persist every changed page the way the editor's save does.

    An existing page is updated with ``PATCH /api/blocks/{block_id}``; the first page of a
    document that had none is created with ``POST /api/blocks`` (``block_type='page'``,
    ``block_index=0``, ``page_number=1``) carrying its content, as ``syncPagesWithBlocks`` in
    the frontend does.
    """
    saved: list[int] = []
    for page in view.dirty_pages():
        if page.block_id is None:
            created = await api.create_block({
                "document_id": view.document["id"],
                "block_type": "page",
                "block_index": page.block.get("block_index") or 0,
                "page_number": page.block.get("page_number") or 1,
                "content": page.serialize(),
            })
            page.block = created
            page.block_id = created["id"]
        else:
            await api.update_block(page.block_id, {"content": page.serialize()})
        saved.append(page.block_id)
    return saved


def changed_blocks(view: DocumentView, saved: list[int]) -> dict[str, Any]:
    return {**describe(view.document), "updated_block_ids": saved}
