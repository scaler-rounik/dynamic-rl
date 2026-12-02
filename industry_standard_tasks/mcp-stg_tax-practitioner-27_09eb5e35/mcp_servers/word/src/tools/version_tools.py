"""Version history (read only): the saved versions the Version History panel shows.

* ``GET /api/versions/document/{id}`` - every saved version of a document; each carries a
  snapshot of the document's pages at that moment (``metadata_snapshot``).

The current content is not a "version": read it with ``get_document_text``.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from ..adapters import pm_render as R
from ..adapters.doc_session import describe, ok, resolve_document, tool_errors
from ..adapters.pm_blocks import DocumentView
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)


def _snapshot_view(document: dict[str, Any], version: dict[str, Any]) -> DocumentView | None:
    """The pages stored in a version's snapshot, as a read-only document view."""
    raw = version.get("metadata_snapshot")
    try:
        snapshot = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None
    pages = snapshot.get("pages") if isinstance(snapshot, dict) else None
    if not isinstance(pages, list):
        return None
    blocks = []
    for index, page in enumerate(pages):
        content = page.get("content") if isinstance(page, dict) else None
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except ValueError:
                content = None
        if not isinstance(content, dict) or content.get("type") != "doc":
            continue
        blocks.append({
            "id": -(index + 1), "document_id": document.get("id"), "block_type": "page",
            "block_index": index, "page_number": index + 1,
            "content": json.dumps(content, ensure_ascii=False), "is_deleted": False,
        })
    return DocumentView(document, blocks) if blocks else None


def _row(version: dict[str, Any], names: dict[Any, Any]) -> dict[str, Any]:
    return {
        "version_number": version.get("version_number"),
        "version_id": version.get("id"),
        "description": version.get("description"),
        "is_auto_save": bool(version.get("is_auto_save")),
        "created_by": version.get("created_by"),
        "created_by_name": names.get(version.get("created_by")),
        "created_at": version.get("created_at"),
    }


@tool_errors
async def list_document_versions(filename: str) -> str:
    async with BackendAPI() as api:
        document = await resolve_document(api, filename, allow_deleted=True)
        versions = await api.list_versions(document["id"])
        names = {u.get("id"): u.get("name") for u in await api.list_users()}
    versions.sort(key=lambda v: (v.get("version_number") or 0, v.get("id") or 0))
    rows = []
    for version in versions:
        row = _row(version, names)
        view = _snapshot_view(document, version)
        if view is not None:
            row["page_count"] = len(view.pages)
            row["word_count"] = R.status_bar_word_count(view)
        rows.append(row)
    return ok(
        f"{len(rows)} saved version(s)",
        **describe(document),
        version_count=len(rows),
        versions=rows,
        note="The current content is not listed here; read it with get_document_text.",
    )


@tool_errors
async def get_document_version(filename: str, version_number: int) -> str:
    if isinstance(version_number, bool) or not isinstance(version_number, int):
        raise ValueError("version_number must be an integer (see list_document_versions)")
    async with BackendAPI() as api:
        document = await resolve_document(api, filename, allow_deleted=True)
        versions = await api.list_versions(document["id"])
        names = {u.get("id"): u.get("name") for u in await api.list_users()}
    version = next((v for v in versions if v.get("version_number") == version_number), None)
    if version is None:
        numbers = sorted(v.get("version_number") for v in versions if v.get("version_number") is not None)
        raise ValueError(
            f"version_number={version_number} does not exist for this document. "
            + (f"Saved versions: {', '.join(str(n) for n in numbers)}." if numbers else "It has no saved versions.")
        )
    view = _snapshot_view(document, version)
    row = _row(version, names)
    if view is None:
        return ok(
            f"Version {version_number} has no readable content snapshot",
            **describe(document), **row, content=None,
        )
    return ok(
        f"Version {version_number} of {document.get('title')!r}",
        **describe(document),
        **row,
        page_count=len(view.pages),
        block_count=view.top_count(),
        content=R.document_text(view),
    )
