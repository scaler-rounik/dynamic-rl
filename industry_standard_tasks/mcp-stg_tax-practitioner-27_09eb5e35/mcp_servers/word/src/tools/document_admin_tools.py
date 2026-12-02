"""Document management tools that mirror the File menu (HTTP, same routes as the UI).

* File > New            -> ``POST /api/documents``
* title edit / Rename   -> ``PATCH /api/documents/{id}``
* File > Create a Copy  -> ``POST /api/documents/{id}/duplicate?new_title=...``
* File > Delete         -> ``DELETE /api/documents/{id}?deleted_by={user}``

plus the discovery reads an agent needs to pick documents and users by id.

The owner of a new document and the user recorded as the deleter are always the app's
current user (``GET /api/health/config``), as in the UI; no tool takes them as input.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters.doc_session import describe, ok, resolve_document, tool_errors
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 512  # documents.title is String(512); the API rejects longer titles


def _clean_title(title: str, argument: str) -> str:
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"{argument} must not be empty")
    cleaned = title.strip()
    if len(cleaned) > MAX_TITLE_LENGTH:
        raise ValueError(f"{argument} is {len(cleaned)} characters long; the maximum is {MAX_TITLE_LENGTH}")
    return cleaned


MY_DOCUMENTS = "My documents"
SHARED_WITH_ME = "Shared with me"
_SECTIONS = {
    "all": None, "": None,
    "mine": MY_DOCUMENTS, "my documents": MY_DOCUMENTS, "my": MY_DOCUMENTS, "owned": MY_DOCUMENTS,
    "shared": SHARED_WITH_ME, "shared with me": SHARED_WITH_ME,
}


def _summary(document: dict[str, Any], folders: dict[int, str] | None = None, listed_under: str | None = None) -> dict[str, Any]:
    owner = document.get("owner") or {}
    return {
        "id": document.get("id"),
        "title": document.get("title"),
        "owner_id": document.get("owner_id"),
        "owner_name": owner.get("name"),
        "listed_under": listed_under,
        "folder_id": document.get("folder_id"),
        "folder": (folders or {}).get(document.get("folder_id")),
        "created_at": document.get("created_at"),
        "updated_at": document.get("updated_at"),
        "is_deleted": bool(document.get("is_deleted")),
    }


@tool_errors
async def list_documents(
    title_contains: str | None = None,
    owner_id: int | None = None,
    include_deleted: bool = False,
    section: str = "all",
) -> str:
    key = (section or "").strip().lower().replace("_", " ")
    if key not in _SECTIONS:
        raise ValueError(f"section={section!r} must be 'all', 'mine' (My documents) or 'shared' (Shared with me)")
    wanted = _SECTIONS[key]
    async with BackendAPI() as api:
        documents = await api.list_documents(include_deleted=include_deleted, owner_id=owner_id)
        current = await api.get_default_user_id()
        # the home page: My documents (owned by the current user) and the Shared tab
        shared_ids = {doc.get("id") for doc in await api.list_shared_documents(current)}

        def section_of(doc: dict[str, Any]) -> str | None:
            if doc.get("owner_id") == current:
                return MY_DOCUMENTS
            return SHARED_WITH_ME if doc.get("id") in shared_ids else None

        if title_contains:
            needle = title_contains.strip().lower()
            documents = [doc for doc in documents if needle in (doc.get("title") or "").lower()]
        if wanted:
            documents = [doc for doc in documents if section_of(doc) == wanted]
        folders = await api.folder_paths(doc.get("folder_id") for doc in documents)
        hint = None
        if not documents and (title_contains or owner_id is not None):
            hint = await _no_document_hint(api, title_contains, owner_id, include_deleted)
    rows = [_summary(doc, folders, section_of(doc)) for doc in documents]
    extra = {"hint": hint} if hint else {}
    counts = {name: sum(1 for row in rows if row["listed_under"] == name) for name in (MY_DOCUMENTS, SHARED_WITH_ME)}
    return ok(f"{len(rows)} document(s)", count=len(rows), current_user_id=current, sections=counts, documents=rows, **extra)


async def _no_document_hint(
    api: BackendAPI, title_contains: str | None, owner_id: int | None, include_deleted: bool
) -> str | None:
    """Why a filtered listing is empty: which of the filters left nothing."""
    everything = await api.list_documents(include_deleted=True)
    needle = (title_contains or "").strip().lower()
    by_title = [doc for doc in everything if needle in (doc.get("title") or "").lower()] if needle else everything
    if needle and not by_title:
        words = [word for word in needle.split() if len(word) > 2]
        near = [doc for doc in everything if not doc.get("is_deleted") and any(w in (doc.get("title") or "").lower() for w in words)]
        if near:
            shown = "; ".join(f"{doc.get('id')}: {doc.get('title')}" for doc in near[:8])
            return f"No title contains {title_contains!r} as a whole. Titles containing one of its words: {shown}."
        return f"No document title contains {title_contains!r} (titles are matched as one piece of text, ignoring case)."
    kept = [doc for doc in by_title if owner_id is None or doc.get("owner_id") == owner_id]
    if not kept:
        return f"{len(by_title)} document(s) match the title, none of them owned by user {owner_id}."
    if not include_deleted and all(doc.get("is_deleted") for doc in kept):
        return f"{len(kept)} matching document(s) are deleted; include_deleted=true lists them."
    return None


@tool_errors
async def list_users() -> str:
    async with BackendAPI() as api:
        users = await api.list_users()
        current = await api.get_default_user_id()
        now = await api.workspace_now()
    rows = [
        {"id": u.get("id"), "name": u.get("name"), "email": u.get("email"), "is_current_user": u.get("id") == current}
        for u in users
    ]
    return ok(
        f"{len(rows)} user(s)",
        current_user_id=current,
        workspace_current_time=now,
        count=len(rows),
        users=rows,
    )


@tool_errors
async def create_new_document(title: str = "Untitled Document") -> str:
    cleaned = _clean_title(title, "title")
    async with BackendAPI() as api:
        owner = await api.get_default_user_id()
        document = await api.create_document(owner_id=owner, title=cleaned)
        now = await api.workspace_now()
    return ok(
        f"Document {cleaned!r} created",
        document_id=document["id"],
        document_name=document.get("title"),
        owner_id=document.get("owner_id"),
        workspace_current_time=now,
    )


@tool_errors
async def rename_document(filename: str, new_title: str) -> str:
    cleaned = _clean_title(new_title, "new_title")
    async with BackendAPI() as api:
        document = await resolve_document(api, filename)
        old_title = document.get("title")
        if cleaned == (old_title or ""):
            return ok("Title unchanged (already the requested title)", **describe(document), previous_title=old_title)
        updated = await api.update_document(document["id"], {"title": cleaned})
    return ok(
        f"Document {document['id']} renamed to {cleaned!r}",
        document_id=updated["id"],
        document_name=updated.get("title"),
        previous_title=old_title,
    )


@tool_errors
async def duplicate_document(filename: str, new_title: str | None = None) -> str:
    async with BackendAPI() as api:
        document = await resolve_document(api, filename)
        if new_title is None:
            # the "Create a Copy Online" dialog pre-fills this name (FileMenu.handleDuplicateDocument)
            title = _clean_title(f"{document.get('title') or 'Untitled'} - Copy", "the default copy title")
        else:
            title = _clean_title(new_title, "new_title")
        copy = await api.duplicate_document(document["id"], title)
        pages = [b for b in await api.get_blocks(copy["id"]) if not b.get("is_deleted")]
        extra = await copy_owner_note(api, copy)
    return ok(
        f"Document {document['id']} copied as {copy.get('title')!r}",
        document_id=copy["id"],
        document_name=copy.get("title"),
        owner_id=copy.get("owner_id"),
        source_document_id=document["id"],
        source_document_name=document.get("title"),
        pages_copied=len(pages),
        **extra,
    )


async def copy_owner_note(api: BackendAPI, copy: dict[str, Any]) -> dict[str, Any]:
    """The note a copy of someone else's document gets: the backend's duplicate route keeps the
    original's owner (the UI passes no new owner) and copies no shares."""
    current = await api.get_default_user_id()
    if copy.get("owner_id") in (None, current):
        return {}
    owner = (copy.get("owner") or {}).get("name") or f"user {copy.get('owner_id')}"
    return {"note": (
        f"The copy keeps the original's owner, {owner} (owner_id {copy.get('owner_id')}), as the editor's copy does, and "
        "has no shares: the home page lists it neither under My documents nor under Shared with me. Use its "
        "document_id to open or edit it."
    )}


@tool_errors
async def delete_document(filename: str) -> str:
    async with BackendAPI() as api:
        document = await resolve_document(api, filename, allow_deleted=True)
        if document.get("is_deleted"):
            return ok(
                "Document was already deleted; nothing changed",
                **describe(document),
                is_deleted=True,
                deleted_by=document.get("deleted_by"),
            )
        user = await api.get_default_user_id()
        deleted = await api.delete_document(document["id"], user)
    return ok(
        f"Document {document['id']} ({document.get('title')!r}) deleted",
        document_id=deleted["id"],
        document_name=deleted.get("title"),
        is_deleted=bool(deleted.get("is_deleted")),
        deleted_by=deleted.get("deleted_by"),
        deleted_at=deleted.get("deleted_at"),
    )
