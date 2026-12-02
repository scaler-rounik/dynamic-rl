"""The server's original document tools: create, read as text, info, outline, list, copy.

All of them go through the backend routes the UI uses (``POST /api/documents``,
``GET /api/documents``, ``GET /api/blocks/document/{id}``,
``POST /api/documents/{id}/duplicate``); nothing is read from a database file.

The reading tools return what an open document shows: its text and, beside the text, the
active comment threads.  They say nothing about resolved comment threads or saved versions -
the page shows neither; those are read with the calls that stand for the Comments pane
(``list_comments`` with ``status``) and the Version History panel
(``list_document_versions`` / ``get_document_version``).
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_render as R
from ..adapters import pm_schema as S
from ..adapters import pm_text as T
from ..adapters.doc_session import describe, doc_metadata, ok, open_document, resolve_document, tool_errors
from ..client.backend_api import BackendAPI
from .comment_admin_tools import beside_text, load_threads
from .document_admin_tools import _clean_title, copy_owner_note

logger = logging.getLogger(__name__)


def strip_docx(name: str) -> str:
    """Document titles carry no file extension; a trailing '.docx' in a name is dropped."""
    cleaned = name.strip()
    return cleaned[:-5].rstrip() if cleaned.lower().endswith(".docx") else cleaned


@tool_errors
async def create_document(filename: str, title: str | None = None) -> str:
    wanted = title if title is not None and str(title).strip() else filename
    if not isinstance(wanted, str):
        raise ValueError("filename must be the new document's title")
    cleaned = _clean_title(strip_docx(wanted), "filename")
    async with BackendAPI() as api:
        owner = await api.get_default_user_id()
        document = await api.create_document(owner_id=owner, title=cleaned)
        now = await api.workspace_now()
    return ok(
        f"Document {cleaned!r} created successfully",
        document_id=document["id"],
        document_name=document.get("title"),
        title=document.get("title"),
        owner_id=document.get("owner_id"),
        workspace_current_time=now,
    )


@tool_errors
async def get_document_text(filename: str) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        # the comments the page shows beside the text: the active threads, and only those
        _document, threads = await load_threads(api, filename, view=view, document=document, include_resolved=False)
    text = R.document_text(view)
    comments = beside_text(threads)
    return ok(
        f"Successfully retrieved document: {document.get('title') or 'Untitled'}",
        **describe(document),
        document={
            "id": document.get("id"),
            "title": document.get("title"),
            "owner_id": document.get("owner_id"),
            "page_count": len(view.pages),
            "block_count": view.top_count(),
            "content": text,
        },
        open_comment_threads=len(comments),
        comments_beside_text=comments,
    )


@tool_errors
async def get_document_info(filename: str) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        # what the open document shows: the active threads beside the text
        comments = await api.list_comments(document["id"], include_resolved=False)
        folders = await api.folder_paths([document.get("folder_id")])
        now = await api.workspace_now()
    tops = view.top_level()
    owner = document.get("owner") or {}
    threads = [c for c in comments if c.get("parent_comment_id") is None]
    return ok(
        f"Document {document.get('id')}: {document.get('title')!r}",
        **describe(document),
        filename=document.get("title") or f"Document {document.get('id')}",
        title=document.get("title"),
        owner_id=document.get("owner_id"),
        owner_name=owner.get("name"),
        folder_id=document.get("folder_id"),
        folder=folders.get(document.get("folder_id")),
        paragraphs=sum(1 for ref in tops if S.is_textblock(ref.node)),
        total_nodes=len(tops),
        tables=len(view.tables()),
        page_count=len(view.pages),
        word_count=R.status_bar_word_count(view),
        open_comment_threads=len(threads),
        created_at=document.get("created_at"),
        updated_at=document.get("updated_at"),
        workspace_current_time=now,
        settings=doc_metadata(document).get("settings", {}),
    )


@tool_errors
async def get_document_outline(filename: str) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
    outline = [
        {
            "level": (ref.node.get("attrs") or {}).get("level", 1),
            "text": T.visible_text(ref.node),
            "paragraph_index": ref.top_index,
            "page": ref.page.page_index + 1,
        }
        for ref in view.top_level() if ref.type == "heading"
    ]
    return ok(f"{len(outline)} heading(s)", **describe(document), outline=outline, heading_count=len(outline))


@tool_errors
async def list_available_documents(directory: str = ".") -> str:
    # ``directory`` is accepted for compatibility; documents are not stored in directories
    async with BackendAPI() as api:
        documents = await api.list_documents(include_deleted=False)
    names = [doc.get("title") or f"Document {doc.get('id')}" for doc in documents]
    return ok(f"{len(names)} document(s)", documents=names, count=len(names))


@tool_errors
async def copy_document(source_filename: str, destination_filename: str | None = None) -> str:
    async with BackendAPI() as api:
        document = await resolve_document(api, source_filename)
        if destination_filename is not None and str(destination_filename).strip():
            title: Any = _clean_title(strip_docx(str(destination_filename)), "destination_filename")
        else:
            # the backend's own default name for a copy
            title = _clean_title(f"Copy of {document.get('title') or 'Untitled'}", "the default copy title")
        copy = await api.duplicate_document(document["id"], title)
        pages = [b for b in await api.get_blocks(copy["id"]) if not b.get("is_deleted")]
        extra = await copy_owner_note(api, copy)
    return ok(
        "Document copied successfully",
        source=document.get("title"),
        source_document_id=document["id"],
        destination=copy.get("title"),
        new_document_id=copy["id"],
        document_id=copy["id"],
        document_name=copy.get("title"),
        owner_id=copy.get("owner_id"),
        pages_copied=len(pages),
        **extra,
    )
